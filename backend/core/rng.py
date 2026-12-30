"""Named, independent random streams derived from one seed.

Each consumer asks for a stream by name. Adding a robot or a new noise source therefore never
changes the numbers another consumer receives, which keeps paired experiments fair.
"""

from __future__ import annotations

import zlib

import numpy as np


def stream(seed: int, *name: str | int) -> np.random.Generator:
    """Return the generator for ``name``. The same seed and name always give the same numbers."""
    key = zlib.crc32("/".join(map(str, name)).encode())
    return np.random.default_rng(np.random.SeedSequence([seed, key]))
