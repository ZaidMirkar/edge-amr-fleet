"""Typed configuration loaded from YAML.

Unknown keys, missing keys, repeated keys, wrong types and impossible values all raise
``ConfigError``, so a typing mistake cannot silently change an experiment.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any, get_type_hints

import yaml

DEFAULT_CONFIG = Path(__file__).resolve().parents[2] / "configs" / "default.yaml"


class ConfigError(ValueError):
    """The configuration is invalid."""


@dataclass(frozen=True)
class WarehouseConfig:
    cell_size: float
    aisles: int
    rack_width: int
    rack_depth: int
    rack_blocks: int
    cross_aisle_width: int
    side_lane_width: int
    drop_stations: int
    chargers: int
    loading_stations: int
    marker_spacing: int


@dataclass(frozen=True)
class RobotConfig:
    radius: float
    mass: float
    max_payload: float
    max_speed: float
    max_accel: float
    max_brake: float
    max_turn_rate: float
    max_turn_accel: float


@dataclass(frozen=True)
class BatteryConfig:
    capacity_wh: float
    idle_power: float
    rolling_resistance: float
    efficiency: float
    charge_power: float
    taper_start: float
    taper_floor: float


@dataclass(frozen=True)
class SensorConfig:
    odom_distance_noise: float
    odom_heading_noise: float
    odom_drift_noise: float
    odom_scale_bias: float
    marker_radius: float
    marker_xy_noise: float
    marker_heading_noise: float
    marker_dropout: float
    scan_beams: int
    scan_range: float
    scan_noise: float
    battery_noise: float


@dataclass(frozen=True)
class SimulationConfig:
    physics_hz: int
    control_hz: int
    scan_hz: int
    near_miss_clearance: float
    transfer_radius: float
    stopped_speed: float


@dataclass(frozen=True)
class AgentConfig:
    cruise_speed: float
    reaction_time: float
    static_margin: float
    foreign_margin: float
    shield_side_margin: float
    obstacle_confirm: float


@dataclass(frozen=True)
class CommConfig:
    state_hz: float
    intent_hz: float
    tasks_hz: float
    suspect_after: float
    lost_after: float
    max_delay: float


@dataclass(frozen=True)
class PlanningConfig:
    cell_time: float
    turn_time: float
    uturn_time: float
    wrong_way_penalty: float


@dataclass(frozen=True)
class CoordinationConfig:
    time_aware: bool
    directional_aisles: bool
    clear_bay_exits: bool
    negotiate: bool
    congestion: bool
    deadlock_detection: bool
    central: bool
    lookahead: int
    intent_horizon: float
    reconsider_every: float
    switch_gain: float
    aging: float
    urgency_weight: float
    max_yield_cost: float
    crowding_alpha: float
    crowding_beta: float
    deadlock_confirm: float
    refuge_time: float
    block_timeout: float
    stall_timeout: float
    boot_wait: float
    isolated_speed: float
    wary_speed: float
    hazard_memory: float


@dataclass(frozen=True)
class TaskConfig:
    auction: bool
    round_time: float
    bid_window: float
    max_bids: int
    age_weight: float
    late_weight: float
    crowding_seconds: float
    lease: float
    service_time: float
    park_after: float
    give_up_time: float
    reserve_soc: float
    emergency_soc: float
    charge_soc: float
    useful_soc: float
    full_soc: float


@dataclass(frozen=True)
class LearningConfig:
    """Weights of the optional learned policy. Unlike other settings they may be negative."""

    enabled: bool
    rank_queue: float
    rank_nearby: float
    rank_remaining: float
    switch_base: float
    switch_nearby: float
    crowd_base: float
    crowd_nearby: float


@dataclass(frozen=True)
class NetworkConfig:
    loss: float
    burst_length: float
    delay_mean: float
    delay_jitter: float


@dataclass(frozen=True)
class Config:
    seed: int
    warehouse: WarehouseConfig
    robot: RobotConfig
    battery: BatteryConfig
    sensors: SensorConfig
    simulation: SimulationConfig
    agent: AgentConfig
    communication: CommConfig
    network: NetworkConfig
    planning: PlanningConfig
    coordination: CoordinationConfig
    tasks: TaskConfig
    learning: LearningConfig

    def __post_init__(self) -> None:
        _validate(self)


_MAY_BE_ZERO = {
    "seed", "chargers", "loading_stations", "odom_distance_noise", "odom_heading_noise",
    "odom_drift_noise", "odom_scale_bias", "marker_xy_noise", "marker_heading_noise",
    "marker_dropout", "scan_noise", "battery_noise", "near_miss_clearance", "max_payload",
    "loss", "delay_mean", "delay_jitter", "wrong_way_penalty", "switch_gain", "aging",
    "urgency_weight", "max_yield_cost", "crowding_alpha", "boot_wait", "age_weight", "late_weight",
    "crowding_seconds",
}


def _validate(cfg: Config) -> None:
    sections = (cfg.warehouse, cfg.robot, cfg.battery, cfg.sensors, cfg.simulation,
                cfg.agent, cfg.communication, cfg.network, cfg.planning,
                cfg.coordination, cfg.tasks)
    for section in sections:
        for f in fields(section):
            value = getattr(section, f.name)
            if isinstance(value, bool):
                continue
            if value < 0 or (value == 0 and f.name not in _MAY_BE_ZERO):
                raise ConfigError(f"{type(section).__name__}.{f.name} is out of range: {value}")
    if cfg.seed < 0:
        raise ConfigError("seed must not be negative")
    if 2 * cfg.robot.radius >= cfg.warehouse.cell_size:
        raise ConfigError("the robot does not fit in a one-cell aisle")
    if cfg.battery.efficiency > 1 or cfg.battery.taper_start >= 1 or cfg.battery.taper_floor > 1:
        raise ConfigError("battery fractions must not exceed 1 (taper_start must be below 1)")
    if cfg.sensors.marker_dropout > 1:
        raise ConfigError("marker_dropout is a probability")
    if cfg.network.loss >= 1 or cfg.network.burst_length < 1:
        raise ConfigError("network loss must be below 1 and burst_length at least 1")
    if cfg.communication.lost_after <= cfg.communication.suspect_after:
        raise ConfigError("lost_after must be longer than suspect_after")
    t = cfg.tasks
    if not t.emergency_soc <= t.reserve_soc <= t.charge_soc < t.useful_soc <= t.full_soc <= 1:
        raise ConfigError("battery thresholds must satisfy emergency <= reserve <= charge < "
                          "useful <= full <= 1")
    sim = cfg.simulation
    if sim.physics_hz % sim.control_hz or sim.control_hz % sim.scan_hz:
        raise ConfigError("physics_hz must divide by control_hz, and control_hz by scan_hz")


def _build(cls: type, data: Any, path: str) -> Any:
    if not isinstance(data, Mapping):
        raise ConfigError(f"{path or 'config'} must be a mapping")
    hints = get_type_hints(cls)
    unknown, missing = set(data) - set(hints), set(hints) - set(data)
    if unknown or missing:
        raise ConfigError(
            f"{path or 'config'}: unknown keys {sorted(map(str, unknown))}, "
            f"missing keys {sorted(missing)}"
        )
    values: dict[str, Any] = {}
    for name, expected in hints.items():
        value, where = data[name], f"{path}.{name}".lstrip(".")
        if expected is bool:
            if not isinstance(value, bool):
                raise ConfigError(f"{where} must be true or false, got {value!r}")
            values[name] = value
        elif expected in (int, float):
            valid = isinstance(value, int) or (expected is float and isinstance(value, float))
            if isinstance(value, bool) or not valid:
                raise ConfigError(f"{where} must be {expected.__name__}, got {value!r}")
            try:
                values[name] = expected(value)
            except OverflowError:
                raise ConfigError(f"{where} is too large") from None
            if not math.isfinite(values[name]):  # YAML knows .nan and .inf
                raise ConfigError(f"{where} must be a normal number, got {value!r}")
        else:
            values[name] = _build(expected, value, where)
    return cls(**values)


def _merge(base: Mapping[str, Any], extra: Mapping[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for key, value in extra.items():
        old = out.get(key)
        both = isinstance(old, Mapping) and isinstance(value, Mapping)
        out[key] = _merge(old, value) if both else value  # type: ignore[arg-type]
    return out


class _Loader(yaml.SafeLoader):
    """Plain YAML would silently use only the last of two sections with the same name."""

    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
        seen = set()
        for key in (k for k, _ in node.value if isinstance(k, yaml.ScalarNode)):
            if key.value in seen:
                raise yaml.constructor.ConstructorError(
                    None, None, f"{key.value!r} appears twice", key.start_mark)
            seen.add(key.value)
        return super().construct_mapping(node, deep)


def _read(path: Path, depth: int = 0) -> Mapping[str, Any]:
    """A YAML file. With ``extends: other.yaml`` it only holds what differs from that file."""
    try:
        data = yaml.load(path.read_text(encoding="utf-8"), _Loader)
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise ConfigError(f"cannot read {path}: {exc}") from exc
    if not isinstance(data, Mapping):
        raise ConfigError(f"{path} must contain a mapping")
    if "extends" not in data:
        return data
    if depth > 5:
        raise ConfigError(f"{path}: files extend each other in a circle")
    rest = {key: value for key, value in data.items() if key != "extends"}
    return _merge(_read(path.parent / str(data["extends"]), depth + 1), rest)


def load_config(
    path: Path | str = DEFAULT_CONFIG, overrides: Mapping[str, Any] | None = None
) -> Config:
    """Load a YAML config, optionally replacing some values with a nested mapping."""
    config: Config = _build(Config, _merge(_read(Path(path)), overrides or {}), "")
    return config
