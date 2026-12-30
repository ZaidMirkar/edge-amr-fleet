"""Distributed right-of-way: a robot enters a cell only after every nearby robot has agreed.

This is Ricart-Agrawala mutual exclusion carried inside the periodic STATE message. Each STATE holds
the sender's complete claims and, for every peer, the number of the newest claim it has processed.

A robot may take a resource when, for every peer that could compete for it,
  1. the peer has processed our claim (its acknowledgement number is high enough), and
  2. the peer's same message shows neither a conflicting hold nor a conflicting claim that wins.

Why two robots cannot both take the same cell: suppose i takes it. Then each peer j had processed
i's claim, and at that moment j neither held the cell nor had a winning claim. If j wants it later,
j needs an acknowledgement from i sent after j's claim, and that message shows that i holds the
cell. Lost packets only delay this, because the next STATE repeats everything.

The argument needs contact. While the network is split, two robots may take the same cell. After it
has healed, ``settle`` makes one of them give the cell back.

Resources are cells, which exclude everybody, and aisles, which allow several robots driving the
same way. Cells provide the safety. Aisle claims only prevent head-on meetings.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Container, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from backend.communication.peers import Link
from backend.core.types import Cell, Pose
from backend.core.untrusted import number, short, whole

NORTHBOUND, SOUTHBOUND, EXCLUSIVE = 1, -1, 0
INSIDE_BONUS = 1_000_000  # a robot already in an aisle outranks any robot waiting outside
FAR = 14.0                # metres; beyond this a peer cannot be competing for our next cells


def cell_key(cell: Cell) -> str:
    return f"{cell.x},{cell.y}"


def key_cell(key: str) -> Cell | None:
    """The cell of a cell resource, or None for an aisle."""
    x, comma, y = key.partition(",")
    return Cell(int(x), int(y)) if comma else None


@dataclass
class PeerView:
    """The coordination part of a peer's newest STATE. ``link`` and ``age`` are kept current."""

    id: str
    link: Link
    age: float
    pose: Pose
    v: float
    boot: int
    version: int
    claims: Mapping[str, tuple[int, int, bool]]  # resource -> (mode, score, held)
    acks: Mapping[str, tuple[int, int]]
    waiting_on: tuple[str, ...]
    wait_score: int
    cannot_yield: bool
    parked: bool
    available: bool = False  # competes for tasks

    @staticmethod
    def parse(peer_id: str, link: Link, age: float, boot: int, body: Mapping[str, Any]) -> PeerView:
        """Raises an error if anything has the wrong type, because the values are used later on."""
        claims = {}
        for resource, mode, score, held in body["c"]:
            key_cell(resource)
            claims[resource] = (whole(mode), whole(score), bool(held))
        x, y, theta = body["p"]
        return PeerView(
            peer_id, link, age, Pose(number(x), number(y), number(theta)), number(body["v"]), boot,
            whole(body["n"]), claims,
            {str(k): (whole(b), whole(n)) for k, (b, n) in body["k"].items()},
            tuple(short(w) for w in body["w"]),
            number(body["ws"]), bool(body["cy"]), bool(body["pk"]), bool(body["a"]),
        )

    @property
    def held_cells(self) -> list[Cell]:
        cells = (key_cell(r) for r, (_, _, held) in self.claims.items() if held)
        return [c for c in cells if c is not None]


@dataclass
class Claim:
    resource: str
    mode: int
    score: int
    since: float
    version: int
    scored_at: float
    held: bool = False


@dataclass(frozen=True)
class Want:
    """A resource needed soon. ``inside`` marks an aisle that the robot is already in."""

    resource: str
    mode: int = EXCLUSIVE
    inside: bool = False


@dataclass
class ClaimBook:
    robot_id: str
    boot: int
    far: float = FAR                     # peers beyond this distance need not answer
    claims: dict[str, Claim] = field(default_factory=dict)
    version: int = 0
    blockers: tuple[str, ...] = ()       # peers in the way of the first missing resource
    refusers: tuple[str, ...] = ()       # those that really compete for it, not just slow to answer
    refused_at: float = -10.0
    blocked_resource: str | None = None
    blocked_since: float | None = None
    may_fall: bool = False               # baseline B1: scores follow a plan that may change
    changed: bool = True                 # something peers should hear about quickly

    def holds(self, resource: str) -> bool:
        claim = self.claims.get(resource)
        return claim is not None and claim.held

    def update(
        self, now: float, pose: Pose, occupied: Sequence[Cell], aisles: Mapping[str, int],
        wanted: Sequence[Want], peers: Sequence[PeerView], score: Callable[[str, float], int],
    ) -> None:
        """Release what is behind us, claim what is ahead and take what is granted.

        ``occupied`` lists the cells our body touches and ``aisles`` the aisles we are in, with the
        direction to assume if we hold no claim there yet.
        ``wanted`` is in driving order. A resource is taken only if all earlier ones are held, since
        a cell beyond a missing one would be of no use. ``score(resource, waited)`` ranks a claim.
        """
        self.changed = False
        here = [cell_key(c) for c in occupied]
        needed = {*here, *aisles, *(w.resource for w in wanted)}
        for resource in [r for r in self.claims if r not in needed]:
            del self.claims[resource]
            self.changed = True
        for resource in here:  # physically ours, whatever anybody thinks
            if not self.holds(resource):
                self._claim(Want(resource), now, score(resource, 0.0)).held = True
        for resource, mode in aisles.items():
            if resource not in self.claims:
                want = Want(resource, mode, inside=True)
                self._claim(want, now, score(resource, 0.0)).held = True

        blockers: set[str] = set()
        missing: str | None = None
        refused = False
        for want in wanted:
            claim = self.claims.get(want.resource)
            if refused:
                # Claiming cells beyond one we were refused would only block others, possibly the
                # very robot that has to leave before we can go on.
                if claim is not None and not claim.held and want.resource not in aisles:
                    del self.claims[want.resource]
                    self.changed = True
                continue
            if claim is None or claim.mode != want.mode:
                claim = self._claim(want, now, score(want.resource, 0.0))
            elif not claim.held and now - claim.scored_at >= 1.0:
                self._rescore(claim, now, score(want.resource, now - claim.since))
            if claim.held or missing is not None:
                continue
            blockers, refused = self._opponents(claim, want, pose, peers)
            if blockers:
                missing = want.resource
            else:
                claim.held = True
                self.changed = True
        self.blockers = tuple(sorted(blockers))
        if missing is None or missing != self.blocked_resource:
            self.refusers = ()
        if refused:
            self.refusers, self.refused_at = self.blockers, now
        elif now - self.refused_at > 1.0:
            self.refusers = ()  # a refusal outlives the short gap while a raised claim is confirmed
        if missing != self.blocked_resource:
            self.blocked_since = None if missing is None else now
        self.blocked_resource = missing

    def settle(
        self, wanted: Sequence[Want], keep: Container[str], peers: Sequence[PeerView],
        touches: Callable[[Pose, str], bool],
    ) -> None:
        """Give back a cell that a peer holds as well, and the ones we wanted after it.

        ``keep`` names the cells that we are in or can no longer stop before. The robot that is in
        the cell keeps it. If neither is, the stronger claim does. Both robots see the same claims,
        so exactly one of them gives way. Never happens between robots that stayed in contact.
        """
        found = False
        for want in wanted:
            claim = self.claims.get(want.resource)
            if claim is None or want.resource in keep or want.mode != EXCLUSIVE:
                continue
            found = found or claim.held and any(
                self._loses(claim, peer, touches) for peer in peers if peer.link is not Link.LOST)
            if found:
                del self.claims[want.resource]
                self.changed = True

    def _loses(
        self, claim: Claim, peer: PeerView, touches: Callable[[Pose, str], bool]
    ) -> bool:
        theirs = peer.claims.get(claim.resource)
        if theirs is None or not theirs[2]:
            return False
        return touches(peer.pose, claim.resource) or (theirs[1], _rank(peer.id)) > (
            claim.score, _rank(self.robot_id))

    def _claim(self, want: Want, now: float, score: int) -> Claim:
        self.version += 1
        self.changed = True
        bonus = INSIDE_BONUS if want.inside else 0
        claim = Claim(want.resource, want.mode, score + bonus, now, self.version, now)
        self.claims[want.resource] = claim
        return claim

    def _rescore(self, claim: Claim, now: float, score: int) -> None:
        """Waiting raises a claim's score. Every change gets a new version, which peers must
        acknowledge before we may take the resource. That keeps the exclusion argument valid."""
        claim.scored_at = now
        if claim.score >= INSIDE_BONUS:
            score += INSIDE_BONUS
        if score > claim.score or (self.may_fall and score != claim.score):
            self.version += 1
            claim.score, claim.version = score, self.version
            self.changed = True

    def _opponents(
        self, claim: Claim, want: Want, pose: Pose, peers: Sequence[PeerView]
    ) -> tuple[set[str], bool]:
        """Peers that prevent us from taking the resource now, and whether any of them really
        competes for it. Otherwise we are only waiting for acknowledgements."""
        out: set[str] = set()
        refused = False
        for peer in peers:
            if peer.link is Link.LOST:
                continue  # it cannot answer; handled by driving on sight
            distance = math.dist(pose[:2], peer.pose[:2]) - 1.5 * peer.age
            if distance > self.far:
                continue
            boot, seen = peer.acks.get(self.robot_id, (-1, -1))
            if boot != self.boot or seen < claim.version:
                out.add(peer.id)
                continue
            theirs = peer.claims.get(claim.resource)
            if theirs is None:
                continue
            mode, score, held = theirs
            if not self._incompatible(want, mode, pose, peer.pose):
                continue
            wins = (score, _rank(peer.id)) > (claim.score, _rank(self.robot_id))
            if held or wins:
                out.add(peer.id)
                refused = True
        return out, refused

    @staticmethod
    def _incompatible(want: Want, mode: int, pose: Pose, other: Pose) -> bool:
        if want.mode == EXCLUSIVE or mode == EXCLUSIVE:
            return True
        if want.mode == mode:
            return False
        if want.inside:  # turning round in an aisle: only robots ahead of us matter
            return (other.y - pose.y) * want.mode > 0
        return True

    def body(self) -> dict[str, Any]:
        """Fields for the STATE message."""
        return {
            "n": self.version,
            "c": [(c.resource, c.mode, c.score, c.held) for c in self.claims.values()],
        }


def _rank(robot_id: str) -> tuple[int, ...]:
    """Tie-break: the alphabetically first ID ranks highest."""
    return tuple(-ord(ch) for ch in robot_id)


def outranks(a: tuple[int, str], b: tuple[int, str]) -> bool:
    """Whether (score, robot ID) ``a`` beats ``b``. A total order, so all robots agree on it."""
    return (a[0], _rank(a[1])) > (b[0], _rank(b[1]))
