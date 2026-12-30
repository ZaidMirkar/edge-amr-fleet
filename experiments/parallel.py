"""Runs independent trials on several cores. Each trial seeds itself, so order cannot matter."""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor

for _name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_name, "1")  # the parallelism is across trials, not inside NumPy


def pmap[T, R](fn: Callable[[T], R], items: Sequence[T], workers: int | None = None) -> list[R]:
    """Like ``list(map(fn, items))`` but parallel. Two cores are left free for the user."""
    count = min(60, workers or max(1, (os.cpu_count() or 2) - 2))  # Windows allows 61
    with ProcessPoolExecutor(max_workers=count) as pool:
        return list(pool.map(fn, items))
