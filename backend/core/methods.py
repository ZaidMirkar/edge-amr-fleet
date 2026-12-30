"""Named method configurations. All share the same robot body, sensors, shield and cell locks."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

STOP_AND_WAIT: dict[str, Any] = {
    "time_aware": False, "directional_aisles": False, "clear_bay_exits": False,
    "negotiate": False, "congestion": False, "deadlock_detection": False,
}
METHODS: Mapping[str, dict[str, Any]] = {
    "P": {},
    "P-": {"tasks": {"auction": False}},
    "B0+": {"coordination": STOP_AND_WAIT},
    "B1": {"coordination": {"central": True}},
    "B0": {"coordination": STOP_AND_WAIT, "tasks": {"auction": False}},
}
LABELS = {
    "P": "Proposed: negotiation + auction",
    "P-": "Negotiation + nearest idle robot",
    "B0+": "Stop-and-wait + auction",
    "B1": "Central planner with full information",
    "B0": "Baseline: stop-and-wait + nearest idle robot",
}


def combine(*parts: Mapping[str, Any]) -> dict[str, Any]:
    """Merge nested settings. Later parts win."""
    out: dict[str, Any] = {}
    for part in parts:
        for key, value in part.items():
            nested = isinstance(value, Mapping) and isinstance(out.get(key), Mapping)
            out[key] = combine(out[key], value) if nested else value
    return out
