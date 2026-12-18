"""Model occupancy and the vector work limit directly from the observed timestamps."""

import json
import sys
from pathlib import Path

import numpy as np

from benchmarks import transit_survey as survey
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development355.analysis import COUNTS, HERE, load
from examples import short_transits as candidates


def count(times, periods, step, width):
    # Encode (period ordinal, one-based phase position) in disjoint ranges.
    t = times - times.min()
    n = len(t)
    wrap = np.ceil(periods / step).astype(np.int64)
    cutoff = np.where(wrap <= 32768, 8, 32)
    require(32 <= n <= 256 and np.all(wrap >= cutoff * n), "short sparse domain")
    p = periods[:, None]
    pos = 1 + np.trunc((t - p * np.floor(t / p)) / step).astype(np.int64)
    require(np.all(pos >= 1) and np.all(pos <= wrap[:, None] + 10), "phase")
    stride = 2_000_000
    base = stride * np.arange(len(periods))[:, None]
    interior = (base + pos)[(pos < wrap[:, None]) | (pos == wrap[:, None] + 10)]
    copies = (base + wrap[:, None] + pos - 1)[pos <= 10]
    occupied = np.unique(np.concatenate((interior, copies)))
    trial = occupied // stride
    changes = np.bincount(trial, minlength=len(periods))
    require(np.all(changes > 0), "empty grid")
    # First occupied position strictly after end minus maximum width.
    first = np.searchsorted(occupied, occupied - width, side="right")
    depth = np.arange(1, len(occupied) + 1) - first
    rank = np.arange(len(occupied)) - (np.cumsum(changes) - changes)[trial]
    group = np.flatnonzero(rank % 4 == 0)
    # Each group runs at least two iterations. It stops after its longest
    # lane. The iteration that detects an empty group costs no budget.
    visits = np.maximum(2, np.maximum.reduceat(depth, group))
    cost = np.bincount(trial[group], weights=visits, minlength=len(periods))
    budget = (changes + 2) * 5
    return np.array(
        [
            len(periods),
            np.count_nonzero(cost > budget),
            changes.sum(),
            int(np.minimum(cost, budget).sum()),
        ]
    )


def run(task, path):
    driver = survey if task == "ztf" else candidates
    curves = candidates.read_curves(path)
    old = load(task, HERE.parent / "development283")["series"]["super"][0]
    require(survey.input_state(curves) == old["input"], "photometry")
    periods, durations = driver.grid()
    step = durations.to_value("day").min() / 10
    widths = np.floor(durations.to_value("day") / step + 0.5)
    require(len(widths) == 5 and np.all(np.diff(widths) >= 0), "widths")
    cumulative = np.zeros(4, dtype=np.int64)
    result = {}
    for n, (_, (t, mag, err)) in enumerate(curves, 1):
        require(np.ptp(mag) > 0 and np.all(err > 0), "constant light curve or missing errors")
        cumulative += count(t, periods.to_value("day"), step, int(widths[-1]))
        if n in COUNTS[task]:
            result[n] = dict(
                zip(
                    ["periods", "over_budget", "changes", "vector_steps"],
                    cumulative.tolist(),
                    strict=True,
                )
            )
    return result


if __name__ == "__main__":
    print(
        json.dumps(
            dict(
                script=sha(Path(__file__)),
                ztf=run("ztf", Path(sys.argv[1])),
                holdout=run("holdout", Path(sys.argv[2])),
            ),
            indent=2,
        )
    )
