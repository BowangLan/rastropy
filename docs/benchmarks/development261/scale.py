"""Untimed, partial independent checks on Fermi unbinned photon partitions."""

import hashlib
import json
import sys
import warnings
from pathlib import Path

import numpy as np
from astropy.stats import Events, bayesian_blocks

import rastropy as r
from rastropy import _native
from rastropy.stats import _events

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from benchmarks.photon_blocks import DATA, FERMI, load, require, sha  # noqa: E402


def digest(array):
    return hashlib.sha256(array.tobytes()).hexdigest()


def check(scores, boundaries, prior, stride):
    """Separate stock fitness calculations. Never use the pruned recurrence."""
    require(boundaries[0] == 0 and np.all(np.diff(boundaries) > 0), "invalid indices")
    n = int(boundaries[-1])
    # A restricted search retaining the real endpoints, counts, widths and penalty.
    # Include every proposed edge so this also tests changes to many blocks at once.
    grid = np.union1d(boundaries, np.arange(0, n, stride))
    best = np.zeros(len(grid))
    last = np.zeros(len(grid), dtype=int)
    for k in range(1, len(grid)):
        candidates = (scores(grid[:k], grid[k]) - prior) + best[:k]
        last[k] = candidates.argmax()
        best[k] = candidates[last[k]]
    at = len(grid) - 1
    trace = [grid[at]]
    while at:
        at = last[at]
        trace.append(grid[at])
    require(np.array_equal(trace[::-1], boundaries), "restricted traceback")

    # On the entire grid, check each insertion and each deletion or move
    # between the nearest unchanged neighbors. No numerical tolerance.
    records = {}

    def compare(kind, gains):
        if gains.size:
            peak = float(np.max(gains))
            require(np.isfinite(peak) and peak <= 0, f"{kind} improves the objective")
            old, maximum = records.get(kind, (0, -np.inf))
            records[kind] = (old + gains.size, max(peak, maximum))

    for k, (left, right) in enumerate(zip(boundaries[:-1], boundaries[1:], strict=True)):
        interior = np.arange(left + 1, right)
        block = scores(left, right)
        compare("insert", scores(left, interior) + scores(interior, right) - (block + prior))
        if k:
            start = boundaries[k - 1]
            pair = scores(start, left) + block
            compare("delete", scores(start, right) + prior - pair)
            moves = np.arange(start + 1, right)
            moves = moves[moves != left]
            compare("move", scores(start, moves) + scores(moves, right) - pair)

    require(records.get("insert", (0,))[0] == n - len(boundaries) + 1, "insert coverage")
    require(records.get("delete", (0,))[0] == len(boundaries) - 2, "delete coverage")
    moves = int((np.diff(boundaries)[:-1] + np.diff(boundaries)[1:] - 2).sum())
    require(records.get("move", (0,))[0] == moves, "move coverage")
    return dict(
        restricted_coordinates=len(grid),
        restricted_transitions=len(grid) * (len(grid) - 1) // 2,
        restricted_traceback_equal=True,
        alternatives={k: dict(count=count, max_gain=gain) for k, (count, gain) in records.items()},
    )


def scorer(model, counts, lengths):
    prefix = np.r_[0.0, counts.cumsum(dtype=np.float64)]

    def evaluate(left, right):
        return model.fitness(prefix[right] - prefix[left], lengths[left] - lengths[right])

    return evaluate


def controls():
    # Two regimes. Omitting the split or adding an extra one changes
    # the restricted optimum. With only the proposed boundaries in the
    # grid, a profitable insertion or move must still be detected.
    model = Events()

    score = scorer(model, np.array([1, 1, 1, 20, 20, 20]), np.arange(6, -1, -1, dtype=float))
    p = 15.0
    check(score, np.array([0, 3, 6]), p, 1)
    for edges, stride, reason in [
        ([0, 6], 1, "restricted traceback"),
        ([0, 6], 6, "insert improves"),
        ([0, 2, 6], 6, "move improves"),
    ]:
        try:
            check(score, np.array(edges), p, stride)
        except ValueError as e:
            require(reason in str(e), str(e))
        else:
            raise ValueError("undetected faulty control")
    try:
        check(score, np.array([0, 3, 4, 6]), p, 6)
    except ValueError as e:
        require(str(e) == "restricted traceback", "extraneous split")
    else:
        raise ValueError("undetected extra boundary")


def examine(path, case, n):
    values, _ = load(path, case, n)
    before = digest(values)
    model = Events()
    t, counts, _ = model.validate_input(values, None, None)
    cells = np.r_[t[0], 0.5 * (t[1:] + t[:-1]), t[-1]]
    lengths = t[-1] - cells
    prior = model.compute_ncp_prior(t.size)
    # Never knowingly start a multi-trillion-candidate fallback on this machine.
    require(_events._admit(model, values, None, None), "unsupported runtime")
    indices = _native.bayesian_events(
        lengths, np.ascontiguousarray(counts, dtype=float), float(prior)
    )
    require(indices is not None, "numeric guard declined")
    with r.accelerate_bayesian_blocks(), r.capture_dispatch() as calls:
        edges = bayesian_blocks(values)
    require(calls["stats.bayesian_blocks", "rust", ""] == 1, "dispatch")
    require(digest(values) == before, "input mutation")
    require(np.all(np.diff(cells) > 0) and np.array_equal(cells[indices], edges), "edge positions")
    boundaries = np.searchsorted(cells, edges)
    require(boundaries[-1] == t.size and counts.sum() == n, "incomplete data")
    require(
        np.array_equal(
            np.histogram(values, bins=edges)[0], np.add.reduceat(counts, boundaries[:-1])
        ),
        "event conservation",
    )
    return dict(
        case=case,
        events=n,
        unique=t.size,
        blocks=edges.size - 1,
        input_sha256=before,
        edges_sha256=digest(edges),
        **check(scorer(model, counts, lengths), boundaries, prior, (t.size + 8191) // 8192),
    )


if __name__ == "__main__":
    path = Path(sys.argv[1]) / FERMI
    require(sha(path) == DATA[FERMI][0], "FITS hash")
    warnings.simplefilter("error")
    controls()
    outcomes = []
    for case in ("arrival", "spectrum"):
        for n in (1048576, 2000000):
            outcomes.append(examine(path, case, n))
    print(json.dumps(outcomes, indent=2, allow_nan=False))
