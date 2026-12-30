import pytest

from backend.core.config import DEFAULT_CONFIG, ConfigError, WarehouseConfig, load_config
from backend.core.types import Cell
from backend.environment.layout import StationKind, WarehouseLayout, ZoneKind
from backend.environment.obstacles import Disc, MovingObstacle
from experiments.layouts import connected


@pytest.fixture(scope="module")
def layout(cfg):
    return WarehouseLayout(cfg.warehouse)


def reachable(layout, start):
    seen, stack = {start}, [start]
    while stack:
        for nxt in layout.neighbours(stack.pop()):
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return seen


@pytest.mark.parametrize("override", [
    {}, {"aisles": 3, "drop_stations": 2, "chargers": 1, "loading_stations": 1},
    {"rack_blocks": 3}, {"cross_aisle_width": 1, "side_lane_width": 1}, {"rack_width": 1},
])
def test_every_free_cell_is_reachable_and_in_exactly_one_zone(override):
    layout = WarehouseLayout(load_config(overrides={"warehouse": override}).warehouse)
    free = {
        Cell(x, y) for x in range(layout.width) for y in range(layout.height)
        if not layout.blocked[x, y]
    }
    assert reachable(layout, next(iter(free))) == free
    zone_cells = [c for z in layout.zones.values() for c in z.cells]
    assert len(zone_cells) == len(set(zone_cells))
    assert set(zone_cells) == free


def test_aisles_are_one_robot_wide(layout):
    aisles = [z for z in layout.zones.values() if z.kind is ZoneKind.AISLE]
    assert len(aisles) == 22
    for cell in (c for z in aisles for c in z.cells):
        assert not layout.is_free(Cell(cell.x - 1, cell.y))
        assert not layout.is_free(Cell(cell.x + 1, cell.y))


def test_every_aisle_has_floor_markers(layout):
    for zone in layout.zones.values():
        if zone.kind is ZoneKind.AISLE:
            assert sum(layout.has_marker(c) for c in zone.cells) == len(zone.cells) // 2


def test_stations_match_config_and_fit_twenty_robots(cfg, layout):
    assert len(layout.stations_of(StationKind.DROP)) == cfg.warehouse.drop_stations
    assert len(layout.stations_of(StationKind.CHARGER)) == cfg.warehouse.chargers
    assert len(layout.stations_of(StationKind.PARKING)) >= 20
    cells = [s.cell for s in layout.stations.values()]
    assert len(cells) == len(set(cells))


def test_too_many_stations_is_rejected(cfg):
    values = {**cfg.warehouse.__dict__, "drop_stations": 50}
    with pytest.raises(ConfigError):
        WarehouseLayout(WarehouseConfig(**values))


def test_centre_and_cell_at_are_inverse(layout):
    for cell in layout.storage_cells:
        assert layout.cell_at(*layout.centre(cell)) == cell


def test_moving_obstacle_patrols_and_yields():
    walker = MovingObstacle("P1", [(0.0, 0.0), (2.0, 0.0)], speed=1.0)
    xs = []
    for _ in range(400):
        walker.move_to(*walker.next_position(0.025, []))
        xs.append(walker.x)
    assert max(xs) == pytest.approx(2.0) and min(xs[200:]) == pytest.approx(0.0)
    blocked = MovingObstacle("P2", [(0.0, 0.0), (2.0, 0.0)])
    assert blocked.next_position(0.025, [Disc(0.8, 0.0, 0.35)]) == (0.0, 0.0)
    assert blocked.next_position(0.025, [Disc(-0.8, 0.0, 0.35)]) != (0.0, 0.0)


@pytest.mark.parametrize("path", sorted((DEFAULT_CONFIG.parent / "layouts").glob("*.yaml")),
                         ids=lambda p: p.stem)
def test_every_layout_file_builds_a_connected_hall(path):
    layout = WarehouseLayout(load_config(path).warehouse)
    assert connected(layout)
    assert layout.stations_of(StationKind.DROP) and layout.stations_of(StationKind.PARKING)


def test_settings_files_can_extend_each_other(tmp_path):
    (tmp_path / "a.yaml").write_text(
        f"extends: {DEFAULT_CONFIG}\nwarehouse: {{aisles: 5}}\n", encoding="utf-8")
    (tmp_path / "b.yaml").write_text("extends: a.yaml\nseed: 7\n", encoding="utf-8")
    cfg = load_config(tmp_path / "b.yaml")
    assert (cfg.seed, cfg.warehouse.aisles, cfg.warehouse.rack_width) == (7, 5, 2)
    (tmp_path / "c.yaml").write_text("extends: c.yaml\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        load_config(tmp_path / "c.yaml")
