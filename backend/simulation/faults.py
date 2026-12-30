"""Scheduled disturbances. A schedule is part of an experiment, so it can be replayed exactly."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from backend.core.types import Cell
from backend.environment.people import Person
from backend.simulation.network import SimNetwork
from backend.simulation.world import World


def _spawn_obstacle(world: World, id: str, waypoints: list[tuple[float, float]],
                    speed: float = 0.6) -> None:
    world.add_obstacle(Person(id, waypoints, world.blocked, world.layout.cell_size, speed))


ACTIONS: Mapping[str, Callable[..., None]] = {
    "fail_robot": World.fail_robot,
    "recover_robot": World.recover_robot,
    "block_cells": World.block_cells,
    "unblock_cells": World.unblock_cells,
    "spawn_obstacle": _spawn_obstacle,
    "remove_obstacle": World.remove_obstacle,
}
NETWORK_ACTIONS: Mapping[str, Callable[..., None]] = {
    "set_loss": SimNetwork.set_loss,
    "partition": SimNetwork.partition,
    "heal": SimNetwork.heal,
    "radio_off": SimNetwork.radio_off,
    "radio_on": SimNetwork.radio_on,
    "add_dead_zone": SimNetwork.add_dead_zone,
    "remove_dead_zone": SimNetwork.remove_dead_zone,
}


@dataclass(frozen=True)
class Fault:
    time: float
    action: str
    args: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        known = {**ACTIONS, **NETWORK_ACTIONS}
        if self.action not in known:
            raise ValueError(f"unknown fault {self.action!r}; expected one of {sorted(known)}")
        if self.time < 0:
            raise ValueError("fault time must not be negative")


class FaultSchedule:
    """Applies each fault once, at the first control tick at or after its time.

    A pallet is dropped only when nobody is on the spot or too close to brake; until then it waits.
    If it is to be cleared before it could be dropped, it is not dropped at all.
    """

    def __init__(self, faults: Iterable[Fault] = ()) -> None:
        self._pending = sorted(faults, key=lambda f: f.time)

    def apply_due(self, world: World, network: SimNetwork | None = None) -> None:
        waiting: list[Fault] = []
        while self._pending and self._pending[0].time <= world.time:
            fault = self._pending.pop(0)
            if fault.action == "block_cells" and not world.can_block(fault.args["cells"]):
                waiting.append(fault)
            elif fault.action == "unblock_cells" and waiting:
                self._clear(fault, waiting, world)
            else:
                apply_fault(fault, world, network)
        self._pending[:0] = waiting

    @staticmethod
    def _clear(fault: Fault, waiting: list[Fault], world: World) -> None:
        """Open the cells that are closed, and forget pallets that still wait for these cells."""
        cells = [Cell(*c) for c in fault.args["cells"]]
        dropped_later = {Cell(*c) for f in waiting for c in f.args["cells"]}
        for i, late in enumerate(waiting):
            rest = [c for c in late.args["cells"] if Cell(*c) not in cells]
            waiting[i] = Fault(late.time, late.action, {"cells": rest})
        waiting[:] = [f for f in waiting if f.args["cells"]]
        closed = [c for c in cells if c in world.blocked_cells or c not in dropped_later]
        if closed:
            world.unblock_cells(closed)


def apply_fault(fault: Fault, world: World, network: SimNetwork | None = None) -> None:
    if fault.action in ACTIONS:
        ACTIONS[fault.action](world, **fault.args)
    elif network is None:
        raise ValueError(f"{fault.action} needs a simulated network")
    else:
        NETWORK_ACTIONS[fault.action](network, **fault.args)
