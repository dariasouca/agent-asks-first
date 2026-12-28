"""Averages with 95% intervals.

The intervals come from a bootstrap over EXAMPLES: draw the same number of examples at random, with
replacement, 5,000 times, and see how much the average moves. Repeating a run doesn't make a small
set of examples bigger, so repeats have to be averaged first.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass
from statistics import fmean

DRAWS = 5000
MIN_EXAMPLES = 5  # with fewer, an interval would look far more certain than it is


@dataclass(frozen=True)
class Estimate:
    """An average over examples. low and high are None if there are too few for an interval."""

    mean: float
    low: float | None
    high: float | None
    examples: int


def estimate(values: Sequence[float], seed: int = 0) -> Estimate:
    if len(values) < MIN_EXAMPLES:
        return Estimate(fmean(values), None, None, len(values))
    rng = random.Random(seed)
    draws = sorted(fmean(rng.choices(values, k=len(values))) for _ in range(DRAWS))
    low, high = draws[int(0.025 * DRAWS)], draws[int(0.975 * DRAWS) - 1]
    return Estimate(fmean(values), low, high, len(values))


def difference(new: dict[str, float], old: dict[str, float]) -> dict[str, float]:
    """new minus old, for the examples that both have."""
    return {example: new[example] - old[example] for example in sorted(new.keys() & old.keys())}
