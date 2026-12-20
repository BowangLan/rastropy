"""Reconstruct Gaussian suffix pruning in NumPy outside all measurement clocks."""

import json
import sys
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.populations import archive
from docs.benchmarks.populations.study import HERE, SIMULATED
from docs.benchmarks.populations.visit import load, signature
from examples import stellar_blocks as stars

CASES = (*stars.KICS, *SIMULATED, "gj1243")


def reconstruction(t, x, s, *, prune=True):
    """Match reverse accumulation, leftmost tie and the Astropy 7.2.4 edge buffer."""
    n = len(t)
    require(n >= 2 and np.all(np.diff(t) > 0) and np.all(s > 0), "strict Gaussian sample")
    a = np.ones_like(x) / s**2
    b = x / s**2
    prior = 4 - np.log(73.53 * 0.05 * n**-0.478)
    # The Rust sum is sequential. np.sum can use a balanced reduction.
    energy = np.cumsum(b * b / a)[-1]
    guard = 128.0 * np.finfo(float).eps * n * (1 + n * prior + energy)
    scores = np.zeros(n + 1)
    back = np.zeros(n + 1, dtype=np.int64)
    first = checked = 0
    for end in range(1, n + 1):
        checked += end - first
        weight = np.cumsum(a[first:end][::-1])[::-1]
        summed = np.cumsum(b[first:end][::-1])[::-1]
        choices = summed**2 / (2 * weight) - prior + scores[first:end]
        i = int(np.argmax(choices))
        best = choices[i]
        scores[end] = best
        back[end] = i + first
        if prune:
            offset = 0
            while offset < i and choices[offset] + prior + guard < best:
                offset += 1
            first += offset

    slots = []
    index = n
    while index and len(slots) < n - 1:
        slots.append(index)
        index = int(back[index])
    cells = np.r_[t[0], 0.5 * (t[1:] + t[:-1]), t[-1]]
    return cells[[0, *slots[::-1]]], checked, n * (n + 1) // 2


def reconstruct(folder, case):
    require(case in CASES, "pruning sample")
    archive.check(folder, case)
    series = load(case, folder)
    edges = []
    used = []
    total = []
    for args in series:
        e, a, b = reconstruction(*args)
        require(len(args[0]) <= a <= b, "candidate count")
        edges.append(e)
        used.append(a)
        total.append(b)
    return dict(
        input=signature(series),
        edges=signature([edges]),
        blocks=[len(e) - 1 for e in edges],
        visited=used,
        possible=total,
    )


def check(rows):
    require(set(rows) == set(CASES), "coverage")
    for name, row in rows.items():
        doc = json.loads((HERE / f"{name}.json").read_bytes())
        observation = doc["outcome"]["blocks"]
        for field in ("input", "edges", "blocks"):
            require(row[field] == observation[field], f"{name} {field}")
        for b, used, total in zip(row["blocks"], row["visited"], row["possible"], strict=True):
            require(0 < b <= used <= total, "counts")


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    observations = {case: reconstruct(folder, case) for case in CASES}
    check(observations)
    expected = (HERE / "candidates.json").read_bytes()
    require(expected == canonical(observations) + b"\n", "work reconstruction")
    for case, row in observations.items():
        print(case, sum(row["visited"]), sum(row["possible"]))
