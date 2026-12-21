"""Check the sampling plan, injected fluxes and detector decisions independently of timings."""

import json
import lzma
import statistics

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.infrared_cadence import search, windows
from docs.benchmarks.infrared_survey import audit as original
from docs.benchmarks.infrared_survey import check
from examples import infrared_search as app


def fingerprint(result):
    t = result.injected
    record = check.partitions(t, result.edges, result.baselines, result.choices)
    c = result.calendar
    record.update(
        calendar=check.arrays(c.coverage, c.patterns, c.lengths),
        selected=check.arrays(result.runs),
        outcomes=check.arrays(result.outcomes),
        patterns=len(c.patterns),
    )
    require(record["fits"] == len(result.choices) * 2 == 10 * len(c.patterns), "fitting counts")
    return record


def verify_injections(v, result):
    """Reconstruct from per-source medians and ranges, without the vectorized index arrays."""
    test = result.injected
    c = result.calendar
    other = windows.calendar(v, independent=True)
    for name in ("coverage", "patterns", "lengths"):
        require(np.array_equal(getattr(c, name), getattr(other, name)), "calendar " + name)
    require(len(test.parents) == 5 * len(c.patterns), "one injection per amplitude")
    checked = np.zeros_like(result.outcomes)
    for row, (source, start, stop) in enumerate(c.patterns):
        a, b = v.offsets[source : source + 2]
        truth = set(range(start, stop))
        require(2 <= len(truth) < b - a and 0 <= start < stop <= b - a, "eligible slice")
        increments = []
        for k in range(2):
            y = statistics.median(v.flux[k, a:b].tolist())
            sigma = statistics.median(v.errors[k, a:b].tolist())
            increments.append((y / 4, y / 2, y, sigma * 4, sigma * 8))
        for j in range(5):
            i = 5 * row + j
            x, z = test.offsets[i : i + 2]
            require(test.parents[i] == i and b - a == z - x, "curve identity")
            require(test.times[x:z].tobytes() == v.times[a:b].tobytes(), "visit dates")
            require(test.errors[:, x:z].tobytes() == v.errors[:, a:b].tobytes(), "fixed errors")
            require(test.counts[x:z].tobytes() == v.counts[a:b].tobytes(), "exposure counts")
            expected = v.flux[:, a:b].copy()
            for k in range(2):
                expected[k, start:stop] += increments[k][j]
            require(test.flux[:, x:z].tobytes() == expected.tobytes(), "injected flux")
            p = result.choices[i].peak
            chosen = set()
            if p is not None:
                chosen = {q for q, t in enumerate(v.times[a:b]) if p.first <= t <= p.last}
                require(len(chosen) >= 2, "two selected visits")
            predicted = (min(chosen), max(chosen) + 1) if chosen else (-1, -1)
            require(tuple(result.runs[row, j]) == predicted, "selected visits")
            common = len(chosen & truth)
            hit = common >= 2 and 2 * common >= len(chosen | truth)
            outcome = 2 if hit else int(bool(chosen))
            checked[source, :, j, outcome] += other.lengths[row]
    require(np.array_equal(checked, result.outcomes), "date-weighted outcomes")


def verify(v, result):
    verify_injections(v, result)
    original.check_predictions(result.injected, result.edges, result.choices, result.baselines)


def archive(result):
    payload = dict(
        edges=[[x.tolist() for x in pair] for pair in result.edges],
        runs=result.runs.tolist(),
        outcomes=result.outcomes.tolist(),
    )
    raw = canonical(payload)
    return lzma.compress(raw, preset=3), digest(raw)


def reconstruct(v, encoded, plain_sha, *, refit=False):
    raw = lzma.decompress(encoded)
    require(digest(raw) == plain_sha, "uncompressed replay")
    replay = json.loads(raw)
    require(canonical(replay) == raw and set(replay) == {"runs", "edges", "outcomes"}, "encoding")
    c = windows.calendar(v)
    test = search.inject(v, c)
    edges = [tuple(np.array(row) for row in pair) for pair in replay["edges"]]
    require(len(edges) == len(test.parents), "all injected cases")
    if refit:
        before = check.arrays(*test)
        current = app.fit(test)
        require(check.arrays(*test) == before, "reference input changed")
        for observed, saved in zip(current, edges, strict=True):
            require(check.arrays(*observed) == check.arrays(*saved), "Astropy refit")
    choices, bases = app.detect(test, edges)
    runs = search.select(test, choices)
    outcomes = search.tally(c, runs)
    require(runs.tolist() == replay["runs"], "replayed selections")
    require(outcomes.tolist() == replay["outcomes"], "replayed outcomes")
    answer = search.Result(c, test, edges, choices, bases, runs, outcomes)
    verify(v, answer)
    return answer
