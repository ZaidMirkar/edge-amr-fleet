"""Ground truth for the warehouse.

The world moves robots, drains batteries and produces sensor readings. It detects collisions but
never prevents them and never advises a robot: avoiding contact is entirely the agents' job.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

import numpy as np

from backend.collision_avoidance.shield import stopping_distance
from backend.core.clock import VirtualClock
from backend.core.config import Config
from backend.core.geometry import disc_cell_clearance, raycast_discs, raycast_grid
from backend.core.types import (
    ActuatorCommand,
    Cell,
    FloatArray,
    Pose,
    SensorFrame,
    VelocityCommand,
)
from backend.environment.layout import StationKind, WarehouseLayout
from backend.environment.obstacles import Disc, MovingObstacle
from backend.simulation.physics import (
    JOULES_PER_WH,
    charge_rate,
    integrate,
    next_velocity,
    power_draw,
)
from backend.simulation.sensors import SensorSuite

log = logging.getLogger(__name__)

TOUCH_TOLERANCE = 1e-9
RELEASE_GAP = 0.05  # a contact is over, and may be counted again, once the gap exceeds this


class WorldError(ValueError):
    """The requested change is impossible in the current world."""


@dataclass
class RobotBody:
    """True physical state of one robot. Agents never see this object."""

    id: str
    pose: Pose
    sensors: SensorSuite
    soc: float = 1.0
    v: float = 0.0
    w: float = 0.0
    command: VelocityCommand = field(default_factory=VelocityCommand)
    item: str | None = None
    payload: float = 0.0
    failed: bool = False
    charging: bool = False
    distance: float = 0.0
    energy_wh: float = 0.0


@dataclass
class Item:
    """A physical load. It is in exactly one place: on the floor or on a robot."""

    id: str
    mass: float
    cell: Cell | None
    carrier: str | None = None


@dataclass(frozen=True)
class SimEvent:
    time: float
    kind: str
    subjects: tuple[str, ...]
    detail: str = ""


class World:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.layout = WarehouseLayout(cfg.warehouse)
        self.clock = VirtualClock(cfg.simulation.physics_hz)
        self.dt = 1.0 / cfg.simulation.physics_hz
        self.robots: dict[str, RobotBody] = {}
        self.obstacles: dict[str, MovingObstacle] = {}
        self.items: dict[str, Item] = {}
        self.events: list[SimEvent] = []
        self.blocked = self.layout.blocked.copy()
        self._blocked_cells: set[Cell] = set()
        self._touching: set[tuple[str, str]] = set()
        self._near: set[tuple[str, str]] = set()

    @property
    def time(self) -> float:
        return self.clock.now()

    @property
    def blocked_cells(self) -> frozenset[Cell]:
        """Cells blocked at runtime, not counting racks and walls."""
        return frozenset(self._blocked_cells)

    def count(self, kind: str) -> int:
        return sum(e.kind == kind for e in self.events)

    # -- changing the scene ------------------------------------------------------------------

    def add_robot(
        self, robot_id: str, cell: Cell, theta: float = math.pi / 2, soc: float = 1.0
    ) -> None:
        cell = Cell(*cell)
        if robot_id in self.robots or robot_id in self.obstacles:
            raise WorldError(f"{robot_id} already exists")
        if not 0.0 < soc <= 1.0:
            raise WorldError("soc must be in (0, 1]")
        if not self.layout.is_free(cell) or self.blocked[cell]:
            raise WorldError(f"{cell} is not free")
        x, y = self.layout.centre(cell)
        self._require_clear(x, y, self.cfg.robot.radius)
        sensors = SensorSuite(self.cfg.sensors, self.cfg.seed, robot_id)
        self.robots[robot_id] = RobotBody(robot_id, Pose(x, y, theta), sensors, soc)

    def add_obstacle(self, obstacle: MovingObstacle) -> None:
        if obstacle.id in self.robots or obstacle.id in self.obstacles:
            raise WorldError(f"{obstacle.id} already exists")
        self._require_clear(obstacle.x, obstacle.y, obstacle.radius)
        self.obstacles[obstacle.id] = obstacle

    def remove_obstacle(self, obstacle_id: str) -> None:
        if self.obstacles.pop(obstacle_id, None) is None:
            raise WorldError(f"unknown obstacle {obstacle_id}")

    def block_cells(self, cells: Iterable[Cell]) -> None:
        """Close cells, for example with a dropped pallet. Rejects cells touching a robot."""
        targets = [Cell(*c) for c in cells]
        for cell in targets:
            if not self.layout.is_free(cell):
                raise WorldError(f"{cell} is not a free cell")
            for name, x, y, radius in self._discs():
                if disc_cell_clearance(x, y, radius, *cell, self.layout.cell_size) < 0:
                    raise WorldError(f"{name} is in the way of blocking {cell}")
        for cell in targets:
            self._blocked_cells.add(cell)
            self.blocked[cell] = True
        self._event("blocked", (), " ".join(f"{c.x},{c.y}" for c in targets))

    def too_close(self, cells: Iterable[Cell]) -> str | None:
        """A moving robot that could not stop any more if these cells were closed now."""
        targets, cfg = list(cells), self.cfg
        for robot in self.robots.values():
            if robot.v < 0.05:
                continue
            reach = 0.2 + stopping_distance(robot.v, cfg.robot.max_brake, cfg.agent.reaction_time)
            x, y, heading = robot.pose
            for step in range(math.ceil(reach / 0.1) + 1):
                ahead = min(reach, step * 0.1)
                at = x + ahead * math.cos(heading), y + ahead * math.sin(heading)
                if any(disc_cell_clearance(*at, cfg.robot.radius, *c, self.layout.cell_size) < 0
                       for c in targets):
                    return robot.id
        return None

    def can_block(self, cells: Iterable[Cell]) -> bool:
        """Whether nobody is on these cells or about to be."""
        targets = [Cell(*c) for c in cells]
        return self.too_close(targets) is None and all(
            disc_cell_clearance(x, y, radius, *cell, self.layout.cell_size) >= 0
            for _, x, y, radius in self._discs() for cell in targets)

    def unblock_cells(self, cells: Iterable[Cell]) -> None:
        targets = [Cell(*c) for c in cells]
        for cell in targets:
            if cell not in self._blocked_cells:
                raise WorldError(f"{cell} was not blocked at runtime")
        for cell in targets:
            self._blocked_cells.discard(cell)
            self.blocked[cell] = False
        self._event("unblocked", (), " ".join(f"{c.x},{c.y}" for c in targets))

    def fail_robot(self, robot_id: str, reason: str = "injected") -> None:
        """Computer and motors lose power. The robot brakes to a stop and stays there."""
        robot = self._robot(robot_id)
        if not robot.failed:
            robot.failed, robot.charging = True, False
            robot.command = VelocityCommand()
            self._event("robot_failed", (robot_id,), reason)

    def recover_robot(self, robot_id: str) -> None:
        robot = self._robot(robot_id)
        if robot.soc <= 0:
            raise WorldError(f"{robot_id} has an empty battery")
        if robot.failed:
            robot.failed = False
            self._event("robot_recovered", (robot_id,))

    def spawn_item(self, item_id: str, cell: Cell, mass: float) -> None:
        cell = Cell(*cell)
        if item_id in self.items:
            raise WorldError(f"{item_id} already exists")
        if not self.layout.is_free(cell):
            raise WorldError(f"{cell} is not a free cell")
        if not 0 < mass <= self.cfg.robot.max_payload:
            raise WorldError(f"mass must be in (0, {self.cfg.robot.max_payload}]")
        self.items[item_id] = Item(item_id, mass, cell)

    # -- actuators (reached through the hardware layer) ----------------------------------------

    def command(self, robot_id: str, cmd: VelocityCommand) -> None:
        robot = self._robot(robot_id)
        if not (math.isfinite(cmd.v) and math.isfinite(cmd.w)):
            raise WorldError(f"{robot_id} sent a non-finite command: {cmd}")
        if not robot.failed:
            robot.command = cmd

    def apply(self, robot_id: str, cmd: ActuatorCommand) -> None:
        """Carry out a full actuator command. Impossible actions are ignored, as on a real robot."""
        self.command(robot_id, cmd.velocity)
        if cmd.action == "pick" and cmd.item is not None:
            self.pick(robot_id, cmd.item)
        elif cmd.action == "drop":
            self.drop(robot_id)
        elif cmd.action == "charge":
            if not self._robot(robot_id).charging:
                self.set_charging(robot_id, True)
        elif cmd.action is not None:
            raise WorldError(f"unknown action {cmd.action!r}")

    def pick(self, robot_id: str, item_id: str) -> bool:
        """Load an item. Returns False if it is not here, the robot is moving, or it is full."""
        robot, item = self._robot(robot_id), self.items.get(item_id)
        if item is None or item.cell is None or robot.item is not None:
            return False
        if not self._parked_at(robot, item.cell):
            return False
        robot.item, robot.payload = item.id, item.mass
        item.cell, item.carrier = None, robot.id
        self._event("item_picked", (robot_id, item_id))
        return True

    def drop(self, robot_id: str) -> bool:
        """Unload at the current cell centre. Returns False if that is not possible."""
        robot = self._robot(robot_id)
        cell = self.layout.cell_at(robot.pose.x, robot.pose.y)
        if robot.item is None or not self._parked_at(robot, cell):
            return False
        item = self.items[robot.item]
        item.cell, item.carrier = cell, None
        robot.item, robot.payload = None, 0.0
        self._event("item_dropped", (robot_id, item.id), f"{cell.x},{cell.y}")
        return True

    def set_charging(self, robot_id: str, on: bool) -> bool:
        """Connect to or leave a charger. Returns whether the robot is now charging."""
        robot = self._robot(robot_id)
        cell = self.layout.cell_at(robot.pose.x, robot.pose.y)
        station = self.layout.station_at(cell)
        at_charger = station is not None and station.kind is StationKind.CHARGER
        robot.charging = on and at_charger and self._parked_at(robot, cell)
        return robot.charging

    # -- sensing -----------------------------------------------------------------------------

    def sense(self) -> dict[str, SensorFrame]:
        """Read every working robot's sensors. Call exactly once per control tick.

        Odometry covers the time since the previous call.
        """
        sim = self.cfg.simulation
        scans: dict[str, FloatArray] = {}
        if self.clock.ticks % (sim.physics_hz // sim.scan_hz) == 0:
            scans = self._true_scans()
        frames = {}
        for robot in self.robots.values():
            if robot.failed:
                continue
            sensors = robot.sensors
            frames[robot.id] = SensorFrame(
                time=self.time,
                odometry=sensors.odometry(robot.v, robot.w),
                battery_soc=sensors.battery(robot.soc),
                payload=robot.payload,
                item=robot.item,
                charging=robot.charging,
                pose_fix=sensors.marker(robot.pose, self.layout),
                scan=sensors.scan(scans[robot.id]) if robot.id in scans else None,
            )
        return frames

    def _true_scans(self) -> dict[str, FloatArray]:
        live = [r for r in self.robots.values() if not r.failed]
        if not live:
            return {}
        limit, beams = self.cfg.sensors.scan_range, self.cfg.sensors.scan_beams
        angles = np.concatenate([r.sensors.beam_angles + r.pose.theta for r in live])
        dirs = np.column_stack((np.cos(angles), np.sin(angles)))
        origins = np.repeat(np.array([[r.pose.x, r.pose.y] for r in live]), beams, axis=0)
        ranges = raycast_grid(origins, dirs, self.blocked, self.layout.cell_size, limit)
        discs = self._discs()
        result = {}
        for i, robot in enumerate(live):
            part = slice(i * beams, (i + 1) * beams)
            px, py, _ = robot.pose
            others = [
                d for d in discs
                if d[0] != robot.id and math.hypot(d[1] - px, d[2] - py) <= limit + d[3]
            ]
            centres = np.array([[d[1], d[2]] for d in others]).reshape(-1, 2)
            radii = np.array([d[3] for d in others])
            to_discs = raycast_discs(origins[part], dirs[part], centres, radii)
            result[robot.id] = np.minimum(ranges[part], to_discs)
        return result

    # -- physics -----------------------------------------------------------------------------

    def step(self) -> None:
        """Advance by one physics step."""
        before = {name: (x, y) for name, x, y, _ in self._discs()}
        robot_discs = [
            Disc(r.pose.x, r.pose.y, self.cfg.robot.radius,
                 r.v * math.cos(r.pose.theta), r.v * math.sin(r.pose.theta))
            for r in self.robots.values()
        ]
        target: dict[str, tuple[float, float]] = {}
        poses: dict[str, Pose] = {}
        accel: dict[str, float] = {}
        for robot in self.robots.values():
            old = abs(robot.v)
            robot.v, robot.w = next_velocity(
                robot.v, robot.w, robot.command, self.cfg.robot, self.dt
            )
            accel[robot.id] = (abs(robot.v) - old) / self.dt
            poses[robot.id] = integrate(robot.pose, robot.v, robot.w, self.dt)
            target[robot.id] = poses[robot.id][:2]
        for obstacle in self.obstacles.values():
            others = robot_discs + [Disc(o.x, o.y, o.radius) for o in self.obstacles.values()
                                    if o is not obstacle]
            target[obstacle.id] = obstacle.next_position(self.dt, others)

        self.clock.advance()
        halted = self._resolve_contacts(before, target)

        for robot in self.robots.values():
            # Power is charged for the attempted motion, even if contact stops the robot.
            self._use_energy(robot, accel[robot.id])
            travelled = 0.0 if robot.id in halted else robot.v * self.dt
            robot.sensors.accumulate(travelled, robot.w * self.dt)
            robot.distance += abs(travelled)
            x, y = target[robot.id]
            robot.pose = Pose(x, y, poses[robot.id].theta)
            if robot.id in halted:
                robot.v = 0.0
        for obstacle in self.obstacles.values():
            if obstacle.id not in halted:
                obstacle.move_to(*target[obstacle.id])

    def _resolve_contacts(
        self, before: dict[str, tuple[float, float]], target: dict[str, tuple[float, float]]
    ) -> set[str]:
        """Hold back bodies that would sink further into something, and log each contact once.

        Holding one body back can create a new contact, so the check repeats until nothing
        changes. Each pass holds back at least one more body, so it always ends.
        """
        radius = {name: r for name, _, _, r in self._discs()}
        pairs = self._close_pairs(before)
        halted: set[str] = set()
        touching: set[tuple[str, str]] = set()
        for name in self.robots:
            gap = self._rack_clearance(*target[name], radius[name])
            if gap <= RELEASE_GAP and (name, "rack") in self._touching:
                touching.add((name, "rack"))  # still the same contact
            if gap < -TOUCH_TOLERANCE:
                touching.add((name, "rack"))
                if gap < self._rack_clearance(*before[name], radius[name]):
                    halted.add(name)
                    target[name] = before[name]

        for obstacle in self.obstacles.values():  # nobody walks through a rack
            x, y = target[obstacle.id]
            gap = self._rack_clearance(x, y, obstacle.radius)
            if gap < -TOUCH_TOLERANCE and gap < self._rack_clearance(
                    *before[obstacle.id], obstacle.radius):
                halted.add(obstacle.id)
                target[obstacle.id] = before[obstacle.id]

        def gap_between(where: dict[str, tuple[float, float]], a: str, b: str) -> float:
            return math.dist(where[a], where[b]) - radius[a] - radius[b]

        changed = True
        while changed:
            changed = False
            for a, b in pairs:
                gap = gap_between(target, a, b)
                if gap >= -TOUCH_TOLERANCE:
                    continue
                touching.add((a, b))
                if gap < gap_between(before, a, b):
                    for name in (a, b):
                        if name not in halted:
                            halted.add(name)
                            target[name] = before[name]
                            changed = True

        for a, b in pairs:
            if (a, b) in self._touching and gap_between(target, a, b) <= RELEASE_GAP:
                touching.add((a, b))
        for a, b in sorted(touching - self._touching):
            both = a in self.robots and b in self.robots
            kind = "rack_collision" if b == "rack" else (
                "robot_collision" if both else "obstacle_collision"
            )
            self._event(kind, (a, b))
        self._touching = touching
        self._log_near_misses(pairs, before, target, gap_between, touching)
        return halted

    def _close_pairs(self, before: dict[str, tuple[float, float]]) -> list[tuple[str, str]]:
        """Pairs near enough to interact during this step. Skipping the rest changes nothing."""
        sizes = [self.cfg.robot.radius, *(o.radius for o in self.obstacles.values())]
        speeds = [self.cfg.robot.max_speed, *(o.speed for o in self.obstacles.values())]
        reach = 2 * (max(sizes) + max(speeds) * self.dt) + self.cfg.simulation.near_miss_clearance
        entries = [(name, *before[name]) for name in before]
        return [
            (a, b)
            for i, (a, ax, ay) in enumerate(entries)
            for b, bx, by in entries[i + 1:]
            if abs(ax - bx) <= reach and abs(ay - by) <= reach
            and (a in self.robots or b in self.robots)
        ]

    def _log_near_misses(
        self,
        pairs: list[tuple[str, str]],
        before: dict[str, tuple[float, float]],
        target: dict[str, tuple[float, float]],
        gap_between: Callable[[dict[str, tuple[float, float]], str, str], float],
        touching: set[tuple[str, str]],
    ) -> None:
        """One event per approach: it re-arms only after the gap opens past the threshold."""
        limit = self.cfg.simulation.near_miss_clearance
        self._near.intersection_update(pairs)
        for pair in pairs:
            gap = gap_between(target, *pair)
            if gap >= limit:
                self._near.discard(pair)
            elif pair not in self._near and gap < gap_between(before, *pair) - 1e-6:
                self._near.add(pair)
                if pair not in touching:
                    self._event("near_miss", pair, f"{gap:.3f}")

    def _rack_clearance(self, x: float, y: float, radius: float) -> float:
        """Gap to the nearest rack or wall. Well inside a free cell this is only a lower bound."""
        size = self.layout.cell_size
        cx, cy = self.layout.cell_at(x, y)
        dx, dy = x - cx * size, y - cy * size
        margin = min(dx, dy, size - dx, size - dy) - radius
        inside = self.layout.in_bounds(Cell(cx, cy))
        if margin > RELEASE_GAP and inside and not self.blocked[cx, cy]:
            return margin
        best = math.inf
        for i in (cx - 1, cx, cx + 1):
            for j in (cy - 1, cy, cy + 1):
                inside = 0 <= i < self.layout.width and 0 <= j < self.layout.height
                if not inside or self.blocked[i, j]:
                    best = min(best, disc_cell_clearance(x, y, radius, i, j, size))
        return best

    def _use_energy(self, robot: RobotBody, accel: float) -> None:
        battery = self.cfg.battery
        if robot.charging and (robot.v != 0 or robot.w != 0):
            robot.charging = False
        if robot.charging:  # the charger also supplies the idle load
            gained = charge_rate(robot.soc, battery) * self.dt / JOULES_PER_WH
            robot.soc = min(1.0, robot.soc + gained / battery.capacity_wh)
        elif not robot.failed:
            watts = power_draw(robot.v, accel, robot.payload, self.cfg.robot, battery)
            used = watts * self.dt / JOULES_PER_WH
            robot.energy_wh += used
            robot.soc = max(0.0, robot.soc - used / battery.capacity_wh)
            if robot.soc == 0.0:
                self.fail_robot(robot.id, "battery empty")

    # -- helpers -----------------------------------------------------------------------------

    def _robot(self, robot_id: str) -> RobotBody:
        try:
            return self.robots[robot_id]
        except KeyError:
            raise WorldError(f"unknown robot {robot_id}") from None

    def _discs(self) -> list[tuple[str, float, float, float]]:
        radius = self.cfg.robot.radius
        discs = [(r.id, r.pose.x, r.pose.y, radius) for r in self.robots.values()]
        return discs + [(o.id, o.x, o.y, o.radius) for o in self.obstacles.values()]

    def _require_clear(self, x: float, y: float, radius: float) -> None:
        if self._rack_clearance(x, y, radius) < 0:
            raise WorldError(f"({x:.2f}, {y:.2f}) overlaps a rack or wall")
        for name, ox, oy, other in self._discs():
            if math.hypot(x - ox, y - oy) < radius + other:
                raise WorldError(f"({x:.2f}, {y:.2f}) overlaps {name}")

    def _parked_at(self, robot: RobotBody, cell: Cell) -> bool:
        sim = self.cfg.simulation
        cx, cy = self.layout.centre(cell)
        close = math.hypot(robot.pose.x - cx, robot.pose.y - cy) <= sim.transfer_radius
        return close and abs(robot.v) <= sim.stopped_speed and not robot.failed

    def _event(self, kind: str, subjects: tuple[str, ...], detail: str = "") -> None:
        event = SimEvent(self.time, kind, subjects, detail)
        self.events.append(event)
        log.info("%.3f %s %s %s", event.time, kind, ",".join(subjects), detail)
