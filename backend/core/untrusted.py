"""Checks for values that arrive from other computers.

MessagePack keeps the types of the sender, so a number may arrive as text, infinity or a list. Used
unchecked, it would fail much later, in code that is far away from the message.
"""

import math
from typing import Any


def number(value: Any) -> Any:
    """The value itself, if it is an ordinary finite number."""
    if not isinstance(value, int | float) or not math.isfinite(value):
        raise ValueError(f"not a number: {value!r:.40}")
    return value


def whole(value: Any) -> int:
    """The value itself, if it is a whole number."""
    if not isinstance(value, int):
        raise ValueError(f"not a whole number: {value!r:.40}")
    return value


def short(value: Any) -> str:
    """The value itself, if it is a text that can be a name."""
    if not isinstance(value, str) or len(value.encode()) > 32:
        raise ValueError(f"not a name: {value!r:.40}")
    return value
