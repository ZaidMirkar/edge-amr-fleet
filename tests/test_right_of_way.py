"""Right-of-way, deadlock detection, prediction and ORCA as separate units."""

import math

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from backend.agents.agent import RobotAgent
from backend.collision_avoidance.orca import Neighbour, orca_velocity
from backend.collision_avoidance.prediction import predict, time_to_collision
from backend.collision_avoidance.right_of_way import (
    NORTHBOUND,
    SOUTHBOUND,
    ClaimBook,
    PeerView,
    Want,
    outranks,
)
from backend.communication.peers import Link
from backend.core.config import load_config
from backend.core.types import Cell, Pose
from backend.deadlock_detection.wait_graph import DeadlockMonitor, choose_victim, find_cycle

ORIGIN = Pose(0, 0, 0)


def view(book, acks, pose=ORIGIN, age=0.0, link=Link.ALIVE):
    body = book.body()
    claims = {c[0]: (c[1], c[2], c[3]) for c in body["c"]}
    return PeerView(book.robot_id, link, age, pose, 0.0, book.boot, body["n"], claims, acks,
                    (), 0, False, False)


@settings(max_examples=300, deadline=None)
@given(st.integers(0, 2**32 - 1), st.sampled_from([0.0, 0.3, 0.7]), st.integers(2, 5),
       st.booleans())
def test_no_two_robots_ever_hold_the_same_resource(seed, loss, robots, may_fall):
    """Random wants, scores, message loss and delays, but no silent robots: exclusion must hold."""
    rng = np.random.default_rng(seed)
    names = [f"R{i}" for i in range(robots)]
    books = {n: ClaimBook(n, 0, may_fall=may_fall) for n in names}
    wants = {n: [] for n in names}
    seen = {n: {} for n in names}      # newest view of each peer
    transit = []                       # (arrival step, order, receiver, view)
    newest = {(a, b): -1 for a in names for b in names}
    granted = 0
    for step in range(150):
        rng.shuffle(transit)
        for item in [m for m in transit if m[0] <= step]:
            transit.remove(item)
            _, order, receiver, message = item
            if order > newest[receiver, message.id]:  # as PeerTable does
                newest[receiver, message.id] = order
                seen[receiver][message.id] = message
        for n in names:
            if rng.random() < 0.15:
                cells = rng.choice(5, rng.integers(0, 4), replace=False)
                wants[n] = [Want(f"{c},0") for c in cells]
            peers = [seen[n][p] for p in names if p in seen[n]]
            if len(peers) < robots - 1:
                wants_now = []  # still listening after start-up
            else:
                wants_now = wants[n]
            books[n].update(step * 0.05, Pose(0, 0, 0), [], {}, wants_now, peers,
                            lambda r, w: int(rng.integers(0, 3)) + int(10 * w))
            acks = {p: (0, v.version) for p, v in seen[n].items()}
            for other in names:
                if other != n and rng.random() >= loss:
                    delay = int(rng.integers(1, 4))
                    transit.append((step + delay, step, other, view(books[n], acks)))
        held = [r for b in books.values() for r, c in b.claims.items() if c.held]
        assert len(held) == len(set(held))
        granted += len(held)
    if loss == 0.0:
        assert granted > 0


def two_books():
    a, b = ClaimBook("R1", 0), ClaimBook("R2", 0)
    return a, b


def test_higher_score_wins_and_ties_go_to_the_first_id():
    for scores, winner in (((5, 9), "R2"), ((9, 5), "R1"), ((5, 5), "R1")):
        a, b = two_books()
        for step in range(4):
            views = view(a, {"R2": (0, b.version)}), view(b, {"R1": (0, a.version)})
            a.update(step * .05, Pose(0, 0, 0), [], {}, [Want("1,1")], [views[1]],
                     lambda r, w, s=scores: s[0])
            b.update(step * .05, Pose(0, 0, 0), [], {}, [Want("1,1")], [views[0]],
                     lambda r, w, s=scores: s[1])
        assert [x.robot_id for x in (a, b) if x.holds("1,1")] == [winner]


@pytest.mark.parametrize("inside, winner", [(None, "R2"), ("R1", "R1"), ("R2", "R2")])
def test_a_cell_taken_twice_during_a_split_is_given_back_by_one(inside, winner):
    """The robot in the cell keeps it. If neither is there, the stronger claim (R2) does."""
    books = two_books()
    for book, score in zip(books, (5, 9), strict=True):
        book.update(0.0, ORIGIN, [], {}, [Want("1,1"), Want("2,1")], [], lambda r, w, s=score: s)
        assert book.holds("1,1") and book.holds("2,1")  # nobody was heard, so nobody objected
    places = {b.robot_id: Pose(1.5, 1.5, 0) if b.robot_id == inside else ORIGIN for b in books}
    for step in range(1, 5):
        a, b = books
        views = (view(a, {"R2": (0, b.version)}, places["R1"]),
                 view(b, {"R1": (0, a.version)}, places["R2"]))
        for book, peer, score in ((a, views[1], 5), (b, views[0], 9)):
            here = {"1,1"} if book.robot_id == inside else set()
            wants = [Want("1,1"), Want("2,1")]
            book.settle(wants, here, [peer], lambda p, r: r == "1,1" and p.x == 1.5)
            book.update(step * 0.05, places[book.robot_id], [Cell(1, 1)] if here else [], {},
                        wants, [peer], lambda r, w, s=score: s)
    assert [b.robot_id for b in books if b.holds("1,1")] == [winner]
    assert sum(b.holds("2,1") for b in books) <= 1


def test_a_robot_at_the_far_end_of_a_long_aisle_must_answer_too():
    """The fixed 14 m were too short for aisles longer than the default ones."""
    cfg = load_config("configs/layouts/long-aisles.yaml")
    book = RobotAgent("R1", cfg, Pose(1.5, 1.5, 0)).nav.book
    silent = view(ClaimBook("R2", 0), {}, Pose(0, cfg.warehouse.rack_depth + 1.5, 0))
    book.update(0.0, ORIGIN, [], {}, [Want("A1", NORTHBOUND)], [silent], lambda r, w: 0)
    assert not book.holds("A1") and book.blockers == ("R2",)


def test_nothing_is_granted_before_the_peer_has_answered():
    a, b = two_books()
    silent = view(b, {})
    a.update(0.0, Pose(0, 0, 0), [], {}, [Want("1,1")], [silent], lambda r, w: 0)
    assert not a.holds("1,1") and a.blockers == ("R2",)
    wrong_boot = view(b, {"R1": (7, 99)})
    a.update(0.1, Pose(0, 0, 0), [], {}, [Want("1,1")], [wrong_boot], lambda r, w: 0)
    assert not a.holds("1,1")


def test_aisles_admit_followers_but_not_oncoming_robots():
    inside = ClaimBook("R1", 0)
    inside.update(0, Pose(4.5, 5, 0), [], {"A1": NORTHBOUND}, [], [], lambda r, w: 0)
    for mode, allowed in ((NORTHBOUND, True), (SOUTHBOUND, False)):
        other = ClaimBook("R2", 0)
        for t in (0.0, 0.1):
            other.update(t, Pose(4.5, 1, 0), [], {}, [Want("A1", mode)],
                         [view(inside, {"R2": (0, other.version)}, Pose(4.5, 5, 0))],
                         lambda r, w: 0)
        assert other.holds("A1") is allowed


def test_claims_behind_a_refused_one_are_withdrawn():
    holder, waiter = two_books()
    holder.update(0, Pose(0, 0, 0), [Cell(1, 1)], {}, [], [], lambda r, w: 0)
    for t in (0.0, 0.1):
        waiter.update(t, Pose(0, 0, 0), [], {}, [Want("1,1"), Want("2,1")],
                      [view(holder, {"R2": (0, waiter.version)})], lambda r, w: 0)
    assert set(waiter.claims) == {"1,1"}


def test_waiting_raises_the_score_and_silent_peers_do_not_block():
    a, b = two_books()
    b.update(0, Pose(0, 0, 0), [Cell(1, 1)], {}, [], [], lambda r, w: 0)
    scores = []
    for i in range(50):
        a.update(i * 0.1, Pose(0, 0, 0), [], {}, [Want("1,1")],
                 [view(b, {"R1": (0, a.version)})], lambda r, w: round(10 * w))
        scores.append(a.claims["1,1"].score)
    assert scores == sorted(scores) and scores[-1] >= 30 and not a.holds("1,1")
    a.update(6.0, Pose(0, 0, 0), [], {}, [Want("1,1")], [view(b, {}, link=Link.LOST)],
             lambda r, w: 0)
    assert a.holds("1,1")


# -- deadlock ----------------------------------------------------------------------------------

def test_find_cycle():
    assert find_cycle({"a": ["b"], "b": ["c"], "c": ["a"]}, "a") == ["a", "b", "c"]
    assert find_cycle({"a": ["b"], "b": ["c"], "c": ["b"]}, "a") is None  # a waits on a cycle
    assert find_cycle({"a": ["x", "b"], "b": ["a"]}, "a") == ["a", "b"]
    assert find_cycle({}, "a") is None


@given(st.dictionaries(st.sampled_from("abcdef"), st.sets(st.sampled_from("abcdef"))))
def test_find_cycle_against_reachability(graph):
    graph = {k: {x for x in v if x != k} for k, v in graph.items()}
    reach, frontier = set(), set(graph.get("a", ()))
    while frontier:
        reach |= frontier
        frontier = {y for x in frontier for y in graph.get(x, ())} - reach
    cycle = find_cycle(graph, "a")
    assert (cycle is not None) == ("a" in reach)
    if cycle:
        assert all(b in graph[a] for a, b in zip(cycle, cycle[1:] + cycle[:1], strict=True))


def test_every_member_chooses_the_same_victim():
    scores = {"a": 5, "b": 3, "c": 3}
    for order in (["a", "b", "c"], ["c", "a", "b"], ["b", "c", "a"]):
        assert choose_victim(order, scores, []) == "c"      # lowest score, then last ID
        assert choose_victim(order, scores, ["c"]) == "b"
    assert choose_victim(["a"], scores, ["a"]) is None
    assert outranks((3, "a"), (3, "b")) and not outranks((3, "b"), (3, "a"))


def test_monitor_ignores_a_momentary_cycle():
    monitor = DeadlockMonitor("a", 1.0)
    cycle = {"a": ["b"], "b": ["a"]}
    assert monitor.update(cycle, 0.0) is None
    assert monitor.update({}, 0.5) is None
    assert monitor.update(cycle, 0.6) is None
    assert monitor.update(cycle, 1.5) is None
    assert monitor.update(cycle, 1.7) == ["a", "b"]


# -- prediction --------------------------------------------------------------------------------

def test_time_to_collision():
    assert time_to_collision((10, 0), (-2, 0), 1.0) == pytest.approx(4.5)
    assert time_to_collision((10, 0), (2, 0), 1.0) == math.inf
    assert time_to_collision((10, 5), (-2, 0), 1.0) == math.inf
    assert time_to_collision((0.5, 0), (0, 0), 1.0) == 0.0


@given(st.floats(-8, 8), st.floats(-8, 8), st.floats(-2, 2), st.floats(-2, 2))
def test_time_to_collision_against_stepping(px, py, vx, vy):
    t = np.arange(0, 20, 0.002)
    close = np.hypot(px + vx * t, py + vy * t) <= 0.7
    got = time_to_collision((px, py), (vx, vy), 0.7)
    if close.any():
        assert got <= t[np.argmax(close)] + 1e-6
    elif got < 20:  # a graze between two samples
        assert math.hypot(px + vx * got, py + vy * got) == pytest.approx(0.7, abs=1e-3)


def test_risk_is_high_on_a_crossing_course_and_an_upper_bound():
    mine = [(0.0, 0.0, 0.0), (4.0, 4.0, 0.0)]
    cross = predict("p", mine, [(0.0, 2.0, -2.0), (4.0, 2.0, 2.0)], (1, 0), (0, 1), 0.35, .05, .05)
    apart = predict("p", mine, [(0.0, 0.0, 3.0), (4.0, 4.0, 3.0)], (1, 0), (1, 0), 0.35, .05, .05)
    assert cross.risk > 0.99 and cross.time == pytest.approx(2.0, abs=0.21)
    assert (cross.x, cross.y) == (pytest.approx(2, abs=.2), pytest.approx(0, abs=.2))
    assert apart.risk < 1e-6
    rng = np.random.default_rng(0)
    still = predict("p", [(0, 0, 0)], [(0, 1.0, 0)], (0, 0), (0, 0), 0.35, 0.2, 0.0)
    noise = rng.normal(0, 0.2, (200000, 2))  # isotropic error of the relative position
    actual = np.mean(np.hypot(1.0 + noise[:, 0], noise[:, 1]) < 0.7)
    assert actual <= still.risk < 2.5 * actual


# -- ORCA --------------------------------------------------------------------------------------

def test_orca_leaves_a_free_robot_alone_and_avoids_a_head_on_one():
    assert orca_velocity((0, 0), (1, 0), (1, 0), 0.35, 1.5, []) == (1, 0)
    a, b, va, vb = np.array([0.0, 0.0]), np.array([6.0, 0.05]), (1.0, 0.0), (-1.0, 0.0)
    closest = 9.0
    for _ in range(200):
        na = orca_velocity(tuple(a), va, (1, 0), 0.35, 1.5, [Neighbour(tuple(b), vb, 0.35)])
        nb = orca_velocity(tuple(b), vb, (-1, 0), 0.35, 1.5, [Neighbour(tuple(a), va, 0.35)])
        va, vb = na, nb
        a, b = a + 0.05 * np.array(va), b + 0.05 * np.array(vb)
        closest = min(closest, float(np.hypot(*(a - b))))
    assert closest >= 0.7 - 1e-3 and a[0] > 5 and b[0] < 1


@given(st.lists(st.tuples(st.floats(-3, 3), st.floats(-3, 3), st.floats(-1, 1), st.floats(-1, 1)),
                max_size=8))
def test_orca_never_exceeds_the_speed_limit(items):
    others = [Neighbour((x, y), (vx, vy), 0.35) for x, y, vx, vy in items]
    vx, vy = orca_velocity((0, 0), (0.5, 0), (1, 0), 0.35, 1.5, others)
    assert math.hypot(vx, vy) <= 1.5 + 1e-6
