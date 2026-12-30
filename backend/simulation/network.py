"""Simulated radio network with loss, bursts, delay, dead zones and partitions.

It carries opaque bytes between named nodes. Robots cannot see its settings; they only notice
missing or late packets, as they would in reality.
"""

from __future__ import annotations

import heapq
import math
from collections.abc import Callable, Iterable

import numpy as np

from backend.core.config import NetworkConfig
from backend.core.rng import stream

Position = tuple[float, float]


class SimNetwork:
    """``position_of`` returns a node's place, or None for nodes not subject to dead zones."""

    def __init__(
        self, cfg: NetworkConfig, seed: int, position_of: Callable[[str], Position | None]
    ) -> None:
        self.loss, self.burst = cfg.loss, cfg.burst_length
        self.delay_mean, self.delay_jitter = cfg.delay_mean, cfg.delay_jitter
        self._seed = seed
        self._position_of = position_of
        self._nodes: list[str] = []
        self._rng: dict[tuple[str, str], np.random.Generator] = {}
        self._in_burst: dict[tuple[str, str], bool] = {}
        self._queue: dict[str, list[tuple[float, int, bytes]]] = {}
        self._count = 0
        self._groups: dict[str, int] = {}
        self._off: set[str] = set()
        self._dead_zones: dict[str, tuple[float, float, float, float]] = {}
        self.sent_packets = self.sent_bytes = self.lost_packets = 0

    def join(self, node: str) -> None:
        if node not in self._queue:
            self._nodes.append(node)
            self._queue[node] = []

    # -- conditions ----------------------------------------------------------------------------

    def set_loss(self, loss: float, burst_length: float = 1.0) -> None:
        if not (0 <= loss < 1 and 1 <= burst_length < math.inf):
            raise ValueError("loss must be in [0, 1) and burst_length at least 1")
        self.loss, self.burst = loss, burst_length

    def partition(self, groups: Iterable[Iterable[str]]) -> None:
        """Only nodes in the same group can talk. Unlisted nodes form one more group."""
        self._groups = {n: i for i, group in enumerate(groups, start=1) for n in group}

    def heal(self) -> None:
        self._groups = {}

    def radio_off(self, robot_id: str) -> None:
        self._off.add(robot_id)

    def radio_on(self, robot_id: str) -> None:
        self._off.discard(robot_id)

    def add_dead_zone(self, name: str, x0: float, y0: float, x1: float, y1: float) -> None:
        x0, y0, x1, y1 = map(float, (x0, y0, x1, y1))
        if not all(map(math.isfinite, (x0, y0, x1, y1))):
            raise ValueError("a dead zone needs four normal numbers")
        self._dead_zones[name] = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))

    def remove_dead_zone(self, name: str) -> None:
        self._dead_zones.pop(name, None)

    @property
    def dead_zones(self) -> dict[str, tuple[float, float, float, float]]:
        return dict(self._dead_zones)

    def reachable(self, node: str) -> bool:
        """Whether the node's radio works where it is now."""
        if node in self._off:
            return False
        place = self._position_of(node)
        if place is None:
            return True
        x, y = place
        return not any(
            x0 <= x <= x1 and y0 <= y <= y1 for x0, y0, x1, y1 in self._dead_zones.values()
        )

    def connected(self, a: str, b: str) -> bool:
        if not (self._groups or self._off or self._dead_zones):
            return True
        same_group = self._groups.get(a, 0) == self._groups.get(b, 0)
        return same_group and self.reachable(a) and self.reachable(b)

    # -- traffic -------------------------------------------------------------------------------

    def send(self, sender: str, data: bytes, now: float) -> None:
        """Send one copy to every other node, as unicast UDP does."""
        for receiver in self._nodes:
            if receiver == sender:
                continue
            self.sent_packets += 1
            self.sent_bytes += len(data) + 28  # IPv4 and UDP headers
            link = (sender, receiver)
            rng = self._rng.get(link)
            if rng is None:
                rng = self._rng[link] = stream(self._seed, "net", *link)
            chance, wait = rng.random(), rng.random()
            if self._drops(link, chance) or not self.connected(sender, receiver):
                self.lost_packets += 1
                continue
            # At least a moment of delay, so nothing can arrive in the tick that sent it.
            delay = max(1e-6, self.delay_mean - self.delay_jitter * math.log(1.0 - wait))
            self._count += 1
            heapq.heappush(self._queue[receiver], (now + delay, self._count, data))

    def _drops(self, link: tuple[str, str], chance: float) -> bool:
        """Independent loss, or the Gilbert-Elliott model when bursts are longer than one.

        In that model a link is either good or in a burst where everything is lost. The two
        switching probabilities give the requested average loss and mean burst length.
        """
        if self.burst <= 1:
            return chance < self.loss
        bad = self._in_burst.get(link, False)
        if bad:
            bad = chance >= 1.0 / self.burst
        else:
            bad = chance < self.loss / (self.burst * (1.0 - self.loss))
        self._in_burst[link] = bad
        return bad

    def receive(self, node: str, now: float) -> list[bytes]:
        queue, out = self._queue[node], []
        while queue and queue[0][0] <= now + 1e-9:
            out.append(heapq.heappop(queue)[2])
        return out
