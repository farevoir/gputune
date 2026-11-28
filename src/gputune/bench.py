"""Statistical comparison of benchmark scores.

The main lesson from the first real tuning session: the very same profile scored 7377 and
7263 in Steel Nomad. Without several runs per profile you end up chasing noise.
"""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass

# Typical run-to-run variation observed in Steel Nomad (standard deviation, %).
DEFAULT_NOISE_PCT = 1.2
MIN_RUNS = 3


@dataclass
class Comparison:
    mean_a: float
    mean_b: float
    diff: float
    diff_pct: float
    threshold: float
    real: bool
    warnings: list[str]

    @property
    def verdict(self) -> str:
        if self.real:
            direction = "better" if self.diff > 0 else "worse"
            return f"B is {direction} than A ({self.diff:+.0f}, {self.diff_pct:+.1f} %): a real difference"
        return f"Difference of {self.diff:+.0f} ({self.diff_pct:+.1f} %): within the noise"


def _sd(scores: list[float], mean_ref: float, noise_pct: float) -> float:
    if len(scores) >= 2:
        return max(statistics.stdev(scores), mean_ref * noise_pct / 200)
    return mean_ref * noise_pct / 100


def compare(a: list[float], b: list[float], noise_pct: float = DEFAULT_NOISE_PCT) -> Comparison:
    """Does B differ from A beyond the noise? Threshold: 2 standard errors of the difference."""
    if not a or not b:
        raise ValueError("both groups need scores")
    ma, mb = statistics.fmean(a), statistics.fmean(b)
    se = math.sqrt(_sd(a, ma, noise_pct) ** 2 / len(a) + _sd(b, ma, noise_pct) ** 2 / len(b))
    threshold = 2 * se
    warnings = [
        f"group {name} has {len(s)} run(s); at least {MIN_RUNS} are recommended"
        for name, s in (("A", a), ("B", b))
        if len(s) < MIN_RUNS
    ]
    diff = mb - ma
    return Comparison(ma, mb, diff, 100 * diff / ma, threshold, abs(diff) > threshold, warnings)
