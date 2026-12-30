"""A robot's sending side: numbers its packets and decides when periodic ones are due."""

from __future__ import annotations

from typing import Any

from backend.communication.codec import MsgType, Packet, PacketError, decode, encode
from backend.communication.peers import PeerTable
from backend.core.config import CommConfig


class Radio:
    def __init__(self, own_id: str, cfg: CommConfig, boot: int, key: bytes | None = None) -> None:
        self.own_id = own_id
        self.cfg = cfg
        self.boot = boot
        self.key = key
        self.peers = PeerTable(own_id, cfg)
        self._seq: dict[MsgType, int] = {}
        self._due: dict[MsgType, float] = {}
        self.outbox: list[bytes] = []

    def receive(self, inbox: list[bytes], now: float) -> list[Packet]:
        """Decode and filter packets. Returns the accepted ones in arrival order."""
        accepted = []
        for data in inbox:
            try:
                packet = decode(data, self.key)
            except PacketError:
                self.peers.stats.malformed += 1
                continue
            if self.peers.accept(packet, now):
                accepted.append(packet)
        return accepted

    def send(self, kind: MsgType, body: Any, now: float) -> None:
        seq = self._seq.get(kind, -1) + 1
        self._seq[kind] = seq
        self.outbox.append(
            encode(Packet(kind, self.own_id, self.boot, seq, float(now), body), self.key)
        )

    def due(self, kind: MsgType, hz: float, now: float, force: bool = False) -> bool:
        """Whether a periodic message should go out now. ``force`` sends early after a change."""
        if not force and now < self._due.get(kind, -1.0) - 1e-9:
            return False
        self._due[kind] = now + 1.0 / hz
        return True

    def drain(self) -> list[bytes]:
        out, self.outbox = self.outbox, []
        return out
