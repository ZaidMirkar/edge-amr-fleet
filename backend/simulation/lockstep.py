"""Deterministic single-process runner.

One control tick is: apply faults, read all sensors, run every controller, then advance physics
until the next tick. Controllers all see the same instant, so their order cannot matter as long
as they share nothing.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Protocol

from backend.core.types import ActuatorCommand, SensorFrame, VelocityCommand
from backend.simulation.faults import FaultSchedule
from backend.simulation.trace import Trace
from backend.simulation.world import World


class Controller(Protocol):
    def step(self, frame: SensorFrame) -> VelocityCommand | ActuatorCommand: ...


class LockstepRunner:
    def __init__(
        self,
        world: World,
        controllers: Mapping[str, Controller],
        faults: FaultSchedule | None = None,
        trace: Trace | None = None,
    ) -> None:
        self.world = world
        self.controllers = controllers
        self.faults = faults or FaultSchedule()
        self.trace = trace
        sim = world.cfg.simulation
        self._substeps = sim.physics_hz // sim.control_hz
        self._control_hz = sim.control_hz

    def tick(self) -> None:
        self.faults.apply_due(self.world)
        frames = self.world.sense()
        if self.trace is not None:
            self.trace.record(self.world)
        for robot_id, frame in frames.items():
            controller = self.controllers.get(robot_id)
            if controller is not None:
                out = controller.step(frame)
                if isinstance(out, VelocityCommand):
                    out = ActuatorCommand(out)
                self.world.apply(robot_id, out)
        for _ in range(self._substeps):
            self.world.step()

    def run(self, seconds: float) -> None:
        for _ in range(round(seconds * self._control_hz)):
            self.tick()
