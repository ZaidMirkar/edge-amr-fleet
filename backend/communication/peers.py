"""What this robot currently knows about the others, and how far that can be trusted."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from backend.communication.codec import MsgType, Packet
from backend.core.config import CommConfig


class Link(Enum):
    ALIVE = "alive"
    SUSPECT = "suspect"  # silent for a moment; do not rely on anything new from it
    LOST = "lost"        # silent for long; its data is history


BASELINE_WINDOW = 10.0


@dataclass
class Peer:
    id: str
    boot: int
    last_heard: float
    link: Link = Link.ALIVE
    seq: dict[MsgType, int] = field(default_factory=dict)
    body: dict[MsgType, Any] = field(default_factory=dict)
    received_at: dict[MsgType, float] = field(default_factory=dict)
    recent: float = float("inf")       # smallest arrival minus sending time in this window
    earlier: float = float("inf")      # the same for the window before
    window_start: float = 0.0
    is_robot: bool = False             # has sent a STATE, now or before a restart


@dataclass
class PeerStats:
    accepted: int = 0
    old: int = 0
    late: int = 0
    malformed: int = 0


class PeerTable:
    """Accepts packets, rejects stale ones and tracks which peers are reachable.

    No clock synchronization is needed. Silence is measured on the local clock. Delay is measured
    relative to the fastest packet of the last 10 to 20 seconds from that peer: the unknown clock
    offset is the same in both, so it cancels out. The window is limited because real clocks drift
    apart. The price is that a delay which grows and then stays constant is noticed only at first.
    """

    def __init__(self, own_id: str, cfg: CommConfig) -> None:
        self.own_id = own_id
        self.cfg = cfg
        self.peers: dict[str, Peer] = {}
        self.stats = PeerStats()

    def accept(self, packet: Packet, now: float) -> bool:
        """Store the packet. Returns False if it must be ignored."""
        if packet.sender == self.own_id:
            return False
        peer = self.peers.get(packet.sender)
        if peer is not None and packet.boot < peer.boot:
            self.stats.old += 1
            return False
        if peer is None or packet.boot > peer.boot:
            link = Link.LOST if peer is None else peer.link
            known = peer is not None and peer.is_robot
            peer = Peer(packet.sender, packet.boot, now, link, window_start=now, is_robot=known)
            self.peers[packet.sender] = peer
        if packet.seq <= peer.seq.get(packet.type, -1):
            self.stats.old += 1
            return False
        offset = now - packet.sent_at
        if now - peer.window_start > BASELINE_WINDOW:
            peer.window_start, peer.earlier, peer.recent = now, peer.recent, offset
        peer.recent = min(peer.recent, offset)
        if offset - min(peer.recent, peer.earlier) > self.cfg.max_delay:
            self.stats.late += 1
            return False
        peer.seq[packet.type] = packet.seq
        peer.body[packet.type] = packet.body
        peer.received_at[packet.type] = now
        peer.last_heard = now
        peer.is_robot |= packet.type is MsgType.STATE
        self.stats.accepted += 1
        return True

    def refresh(self, now: float) -> list[tuple[str, Link, Link]]:
        """Update every link state. Returns the changes as (peer, old, new)."""
        changes = []
        for peer in self.peers.values():
            if not peer.is_robot:
                continue  # not a robot, for example the source that announces tasks
            silence = now - peer.last_heard
            link = Link.ALIVE
            if silence > self.cfg.lost_after:
                link = Link.LOST
            elif silence > self.cfg.suspect_after:
                link = Link.SUSPECT
            if link is not peer.link:
                changes.append((peer.id, peer.link, link))
                peer.link = link
        return changes

    def with_link(self, *links: Link) -> list[Peer]:
        """Peers in the given states, in ID order so that every run is identical."""
        return [p for _, p in sorted(self.peers.items())
                if p.link in links and p.is_robot]

    def latest(self, peer_id: str, kind: MsgType) -> Any | None:
        peer = self.peers.get(peer_id)
        return None if peer is None else peer.body.get(kind)

    def age(self, peer_id: str, kind: MsgType, now: float) -> float:
        peer = self.peers.get(peer_id)
        if peer is None or kind not in peer.received_at:
            return float("inf")
        return now - peer.received_at[kind]
