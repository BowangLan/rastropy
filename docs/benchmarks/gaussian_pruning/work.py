"""Outside the clocks, count candidate scores in an independent Python replay.

Use NumPy reverse cumulative sums for every endpoint. Compare every certified
predecessor, even away from the final path. This measures recurrence work only.
"""

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.gaussian_pruning import long, study
from docs.benchmarks.populations import visit

EPSILON = 2.0**-52
HERE = study.HERE


def reverse(a, b, prior):
    """Return all reverse starts, work and the first opportunity to try forward sums."""
    n = len(a)
    energy = np.cumsum(b * b / a)[-1]
    guard = 128 * EPSILON * n * (1 + n * prior + energy)
    previous = np.zeros(n + 1)
    winners = [0]
    count = first = 0
    trigger = None
    for j in range(1, n + 1):
        if trigger is None and n >= 1024 and prior > 0 and j - first >= 384 and j <= n // 2:
            trigger = count
        count += j - first
        weight = np.cumsum(a[first:j][::-1])
        total = np.cumsum(b[first:j][::-1])
        scores = ((total * total / (2 * weight))[::-1] - prior) + previous[first:j]
        best = int(np.argmax(scores))
        previous[j] = scores[best]
        winners.append(first + best)
        # Discard only the leading consecutive dominated starts.
        left = np.flatnonzero(scores[:best] + prior + guard >= scores[best])
        first += int(left[0]) if len(left) else best
    return winners, count, trigger


def bound(a, b, p, d):
    """Use explicit sequential sums. Built-in sum(float) varies with Python version."""
    charge = mass = peak = low = high = level = norm = 0.0
    for w, x in zip(a, b, strict=True):
        charge += x * x / w
        mass += w
        peak = max(peak, abs(x) / w)
        level += x
        low, high = min(low, level), max(high, level)
        norm += abs(x)
    extent = (high - low + 4 * d * norm) * peak
    residual = charge / 2 - level * level / (2 * mass)
    magnitude = 1.01 * (1 + p + min(extent, charge) + math.sqrt(p * charge) + 1e-6 * charge)
    return magnitude, residual + 128 * d * (1 + p + charge) < p


@dataclass(slots=True)
class Segment:
    start: int
    previous: float
    excluded: tuple = (math.inf, -math.inf)
    lo: float = -math.inf
    hi: float = math.inf
    weight: float = 0.0
    total: float = 0.0
    score: float = 0.0

    def roots(self, margin):
        center = self.total / self.weight
        radius = math.sqrt(2 * margin / self.weight)
        return center - radius, center + radius

    def intersects(self, outer):
        self.lo = max(self.lo, outer[0])
        self.hi = min(self.hi, outer[1])
        excludes = self.excluded[0] <= self.lo and self.hi <= self.excluded[1]
        return self.lo <= self.hi and not excludes


def forward(weights, b, p, exact):
    """Parallel calculation of the decisions in functional.rs with Python scalars."""
    a, b = weights.tolist(), b.tolist()
    n = len(a)
    d = EPSILON * n
    scale, constant = bound(a, b, p, d)
    if constant:
        require(not any(exact), "constant shortcut")
        return "one block", 0, n
    if 128 * d * scale >= p:
        return "initial bound", 0, 0
    proven = [True]
    starts = [Segment(0, 0)]
    count = 0
    for j, (w, x) in enumerate(zip(a, b, strict=True), 1):
        if count + len(starts) > n * 1024:
            return "work limit", count, sum(proven) - 1
        count += len(starts)
        for seg in starts:
            seg.weight += w
            seg.total += x
            seg.score = seg.total * seg.total / (2 * seg.weight) - p + seg.previous
        best = max(starts, key=lambda s: s.score)
        next_best = max((s.score for s in starts if s is not best), default=-math.inf)
        scale = max(scale, abs(best.score))
        guard = 128 * d * scale
        if guard >= p:
            return "later bound", count, sum(proven) - 1
        certain = best.score - next_best > guard
        require(not certain or exact[j] == best.start, f"prefix {j}")
        proven.append(certain)
        if j == n:
            break

        low, high = best.roots(p - guard)
        keep = []
        for seg in starts:
            margin = (seg.score - best.score) + p
            if margin > guard:
                left, right = seg.roots(margin - guard)
                if right >= low and left <= high:
                    low, high = min(low, left), max(high, right)
            if margin + guard >= 0 and seg.intersects(seg.roots(margin + guard)):
                keep.append(seg)
        keep.append(Segment(j, best.score, (low, high)))
        starts = keep
    j = n
    while j:
        if not proven[j]:
            return "traceback", count, sum(proven) - 1
        j = exact[j]
    return "certified", count, sum(proven) - 1


def count(t, x, sigma):
    require(np.all(np.diff(t) > 0) and np.all(sigma > 0), "measurement order")
    n = len(t)
    a = np.ones_like(x) / sigma**2
    b = x / sigma**2
    p = float(4 - np.log(73.53 * 0.05 * n**-0.478))
    exact, old, trigger = reverse(a, b, p)
    indices = []
    j = n
    while j and len(indices) < n - 1:
        indices.append(j)
        j = exact[j]
    cells = np.r_[t[0], 0.5 * (t[1:] + t[:-1]), t[-1]]
    edges = cells[[0, *reversed(indices)]]
    status, extra, proven = ("short suffix", 0, 0) if trigger is None else forward(a, b, p, exact)
    accepted = status in ("certified", "one block")
    rev = trigger if accepted else old
    return edges, dict(
        points=n,
        blocks=len(edges) - 1,
        exhaustive=n * (n + 1) // 2,
        reverse=old,
        trigger=trigger,
        forward=extra,
        proven=proven,
        status=status,
        total=rev + extra,
    )


def check(case, row):
    require(case in study.CASES, "case")
    earlier = None
    if case not in study.LONG:
        earlier = json.loads((study.base.HERE / "candidates.json").read_bytes())[case]
        for key in ("input", "edges"):
            require(earlier[key] == row[key], f"historical {key}")
    require(len(row["curves"]) == study.base.COUNTS.get(case, 1), "number of curves")
    for i, c in enumerate(row["curves"]):
        n, trigger = c["points"], c["trigger"]
        require(1 <= c["blocks"] < n and c["exhaustive"] == n * (n + 1) // 2, "endpoints")
        require(n <= c["reverse"] <= c["exhaustive"], "reverse count")
        require(0 <= c["forward"] <= 1024 * n and 0 <= c["proven"] <= n, "forward count")
        if earlier:
            require(c["blocks"] == earlier["blocks"][i], "historical partition")
            require(c["reverse"] == earlier["visited"][i], "historical work")
        if trigger is None:
            require(c["status"] == "short suffix" and not c["forward"], "no attempt")
        else:
            require(n >= 1024 and 0 < trigger < c["reverse"], "attempt")
        accepted = c["status"] in ("certified", "one block")
        rev = trigger if accepted else c["reverse"]
        require(c["total"] == rev + c["forward"], "include reverse and forward scores")


def reconstruct(folder, case):
    study.inputs(folder, case)
    series = long.samples(case) if case in study.LONG else visit.load(case, folder)
    edges, counts = zip(*(count(*args) for args in series), strict=True)
    row = dict(input=visit.signature(series), edges=visit.signature([edges]), curves=list(counts))
    check(case, row)
    return row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--save", type=Path, help="write a new file instead of comparing")
    opts = parser.parse_args()
    rows = {}
    for key in study.CASES:
        row = rows[key] = reconstruct(opts.folder, key)
        curves = row["curves"]
        print(key, sum(c["reverse"] for c in curves), sum(c["total"] for c in curves), flush=True)
    raw = canonical(rows) + b"\n"
    if opts.save:
        with opts.save.open("xb") as out:
            out.write(raw)
    else:
        require(raw == (HERE / "work.json").read_bytes(), "work counts")
