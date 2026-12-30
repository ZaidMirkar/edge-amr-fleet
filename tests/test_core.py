import math

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from backend.core.clock import VirtualClock
from backend.core.config import ConfigError, load_config
from backend.core.geometry import approach, raycast_discs, raycast_grid, wrap_angle
from backend.core.rng import stream


@pytest.mark.parametrize("override", [
    {"warehouse": {"aisels": 3}},                       # misspelled key
    {"robot": {"radius": 0.6}},                         # does not fit in an aisle
    {"robot": {"mass": "heavy"}},
    {"warehouse": {"aisles": 2.5}},
    {"warehouse": {"aisles": True}},
    {"simulation": {"control_hz": 30}},                 # 40 is not divisible by 30
    {"battery": {"efficiency": 1.2}},
    {"sensors": {"scan_range": -1}},
    {"robot": None},
])
def test_bad_config_is_rejected(override):
    with pytest.raises(ConfigError):
        load_config(overrides=override)


def test_missing_key_and_missing_file_are_rejected(tmp_path):
    path = tmp_path / "c.yaml"
    path.write_text("seed: 1\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="missing"):
        load_config(path)
    with pytest.raises(ConfigError, match="cannot read"):
        load_config(tmp_path / "none.yaml")


def test_override_changes_only_the_named_value(cfg):
    other = load_config(overrides={"robot": {"mass": 99}})
    assert other.robot.mass == 99.0
    assert other.robot.radius == cfg.robot.radius


def test_random_streams_are_repeatable_and_independent():
    a, again, b = stream(1, "R01", "scan"), stream(1, "R01", "scan"), stream(1, "R02", "scan")
    first = a.random(5)
    assert np.array_equal(first, again.random(5))
    assert not np.array_equal(first, b.random(5))
    assert not np.array_equal(first, stream(2, "R01", "scan").random(5))


def test_virtual_clock_does_not_drift():
    clock = VirtualClock(40)
    for _ in range(40 * 3600):
        clock.advance()
    assert clock.now() == 3600.0


@given(st.floats(-1e3, 1e3))
def test_wrap_angle(angle):
    wrapped = wrap_angle(angle)
    assert -math.pi <= wrapped <= math.pi
    assert math.isclose(math.cos(wrapped), math.cos(angle), abs_tol=1e-9)
    assert math.isclose(math.sin(wrapped), math.sin(angle), abs_tol=1e-9)


@given(st.floats(-5, 5), st.floats(-5, 5), st.floats(0.01, 1))
def test_approach_never_overshoots(current, target, step):
    result = approach(current, target, step)
    assert abs(result - current) <= step + 1e-12
    assert min(current, target) - 1e-12 <= result <= max(current, target) + 1e-12


def test_raycast_grid_known_distances():
    blocked = np.zeros((10, 10), dtype=bool)
    blocked[7, 2] = True
    origins = np.array([[2.5, 2.5], [2.5, 2.5], [2.5, 2.5], [2.5, 5.5]])
    dirs = np.array([[1.0, 0.0], [0.0, -1.0], [-1.0, 0.0], [1.0, 0.0]])
    np.testing.assert_allclose(raycast_grid(origins, dirs, blocked, 1.0, 6.0), [4.5, 2.5, 2.5, 6.0])


@given(st.floats(1.1, 8.9), st.floats(1.1, 8.9), st.floats(0, 2 * math.pi), st.integers(0, 99))
def test_raycast_grid_matches_fine_stepping(x, y, angle, seed):
    """Compare with a slow reference that samples every millimetre."""
    blocked = np.random.default_rng(seed).random((10, 10)) < 0.2
    blocked[int(x), int(y)] = False
    direction = np.array([[math.cos(angle), math.sin(angle)]])
    got = raycast_grid(np.array([[x, y]]), direction, blocked, 1.0, 6.0)[0]
    t = np.arange(0, 6.0, 0.001)
    cx = np.floor(x + t * direction[0, 0]).astype(int)
    cy = np.floor(y + t * direction[0, 1]).astype(int)
    out = (cx < 0) | (cy < 0) | (cx > 9) | (cy > 9)
    hit = out | blocked[np.clip(cx, 0, 9), np.clip(cy, 0, 9)]
    reference = t[np.argmax(hit)] if hit.any() else 6.0
    # The walk must never see further than the reference. It may see closer, by clipping a corner
    # too thin for the reference to sample.
    assert got <= reference + 1e-9
    if got < reference - 0.002:
        point = np.array([x, y]) + got * direction[0]
        assert np.abs(point - np.round(point)).min() < 1e-6


def test_raycast_discs():
    origin, east = np.array([[0.0, 0.0]]), np.array([[1.0, 0.0]])
    discs = np.array([[5.0, 0.0], [-3.0, 0.0], [4.0, 2.0]])
    radii = np.array([0.5, 0.5, 0.5])
    assert raycast_discs(origin, east, discs, radii)[0] == pytest.approx(4.5)
    assert raycast_discs(origin, east, np.empty((0, 2)), np.empty(0))[0] == np.inf
    assert raycast_discs(origin, east, np.array([[0.1, 0.0]]), np.array([0.5]))[0] == 0.0


@pytest.mark.parametrize("value", [math.nan, math.inf, 10**400])
def test_numbers_that_are_no_numbers_are_rejected(value):
    with pytest.raises(ConfigError):
        load_config(overrides={"robot": {"mass": value}})


def test_repeated_section_and_wrong_encoding_are_rejected(tmp_path):
    path = tmp_path / "c.yaml"
    path.write_text("seed: 1\nseed: 2\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="twice"):
        load_config(path)
    path.write_text("seed: 1\n", encoding="utf-16")
    with pytest.raises(ConfigError, match="cannot read"):
        load_config(path)
