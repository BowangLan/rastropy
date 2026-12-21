"""Scalar visit, alert and calendar checks, independent of the measured implementation."""

import json
import lzma
import math
from statistics import median

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.infrared_alerts import search
from docs.benchmarks.infrared_cadence import windows
from docs.benchmarks.infrared_survey import audit as original
from docs.benchmarks.infrared_survey import check
from examples import infrared_search as app


def fingerprint(r):
    record = check.partitions(r.sample, r.edges, r.states, r.choices)
    record.update(
        samples_count=len(r.sample.parents),
        patterns=len(r.calendar.visit),
        calendar=check.arrays(*r.calendar),
        selected=digest(canonical(r.alerts)),
        outcomes=check.arrays(r.kinds, r.ticks),
    )
    return record


def expected(t, y, s, bases):
    if bases is None:
        return None
    joint = {i for i in range(len(t)) if all(b.high[i] for b in bases)}
    if any(i + 1 in joint for i in joint):
        return None
    scores = []
    for i in sorted(joint):
        a = 0.0
        for k in (0, 1):
            b = bases[k]
            scale = max(math.hypot(float(s[k, i]), b.error), b.scatter)
            a += (float(y[k, i]) - b.mean) / scale
        scores.append((a, -i))
    if not scores:
        return None
    score, negative = max(scores)
    return -negative, float(t[-negative]), score


def verify_alerts(r):
    v = r.sample
    original.check_predictions(v, r.edges, r.choices, r.states)
    for i, (start, stop) in enumerate(zip(v.offsets[:-1], v.offsets[1:], strict=True)):
        ref = expected(
            v.times[start:stop], v.flux[:, start:stop], v.errors[:, start:stop], r.states[i]
        )
        require(canonical(ref) == canonical(r.alerts[i]), "review priority or score")
        require(r.alerts[i] is None or r.choices[i].peak is None, "one lead per source")


def same_first(v, r):
    size = len(v.parents)
    test = r.sample
    for before, after in zip(v, test, strict=True):
        prefix = after[..., : before.shape[-1]]
        require(
            before.dtype == after.dtype and before.tobytes() == prefix.tobytes(), "unaltered source"
        )
    if size == 1164:
        recorded = json.loads(lzma.decompress(search.earlier.ARCHIVE.read_bytes()))["original"]
        require(
            canonical(r.choices[:size]) == canonical(recorded["choices"]), "historical candidates"
        )
        require(
            canonical(encoded(r.edges[:size])) == canonical(recorded["edges"]), "historical edges"
        )


def verify_injections(v, r):
    """One independent boundary sweep per curve and duration, direct per-visit increments."""
    same_first(v, r)
    field = search.fields(v)
    n = len(field.parents)
    totals = np.zeros_like(r.ticks)
    pos = 0
    curves = 2 * n
    for i, (a, b) in enumerate(zip(field.offsets[:-1], field.offsets[1:], strict=True)):
        if b - a < 2:
            continue
        t = field.times[a:b]
        y = field.flux[:, a:b]
        s = field.errors[:, a:b]
        w = windows.ticks(t)
        lookup = [
            windows.sweep(
                w,
                d * windows.TICKS,
                windows.FIRST * windows.TICKS,
                (windows.LAST - d) * windows.TICKS,
            )
            for d in search.DAYS
        ]
        changes = []
        for k in (0, 1):
            middle = median(y[k].tolist())
            sigma = median(s[k].tolist())
            changes.append(
                [
                    middle / 4,
                    middle / 2,
                    middle,
                    4 * sigma,
                    8 * sigma,
                    middle / 2 if k == 0 else 0.0,
                    middle / 2 if k == 1 else 0.0,
                ]
            )
        for j in range(len(t)):
            require(
                (r.calendar.source[pos], r.calendar.visit[pos]) == (i, j), "complete visit order"
            )
            amounts = [d.get((j, j + 1), 0) for d in lookup]
            require(r.calendar.lengths[pos].tolist() == amounts, "date weights")
            for level, add in enumerate(zip(*changes, strict=True)):
                u, z = r.sample.offsets[curves : curves + 2]
                require(
                    z - u == len(t) and r.sample.parents[curves] == 2 * n - 1 - curves,
                    "label and size",
                )
                require(np.array_equal(field.counts[a:b], r.sample.counts[u:z]), "retained counts")
                require(t.tobytes() == r.sample.times[u:z].tobytes(), "unchanged times")
                require(s.tobytes() == r.sample.errors[:, u:z].tobytes(), "unchanged errors")
                expected_y = y.copy()
                expected_y[:, j] += add
                require(expected_y.tobytes() == r.sample.flux[:, u:z].tobytes(), "injection")
                added = r.alerts[curves]
                if added is None:
                    status = "run" if r.choices[curves].peak is not None else "none"
                elif added.date != t[j]:
                    status = "elsewhere"
                elif r.alerts[n + i] is not None and r.alerts[n + i].date == t[j]:
                    status = "existing"
                else:
                    status = "added"
                which = search.KINDS.index(status)
                require(r.kinds[pos, level] == which, "credit")
                totals[i, :, level, which] += amounts
                curves += 1
            pos += 1
    require(curves == len(r.sample.parents) and pos == len(r.calendar.visit), "all eligible visits")
    require(np.array_equal(totals, r.ticks), "time in each outcome")
    require(
        np.all(
            totals.sum(axis=-1) <= np.array([windows.span(d) for d in search.DAYS])[None, :, None]
        ),
        "calendar limits",
    )


def verify(v, r):
    verify_injections(v, r)
    verify_alerts(r)


def encoded(edges):
    return [None if e is None else [row.tolist() for row in e] for e in edges]


def archive(r):
    raw = canonical(
        dict(
            edges=encoded(r.edges), alerts=r.alerts, kinds=r.kinds.tolist(), ticks=r.ticks.tolist()
        )
    )
    return lzma.compress(raw, preset=3), digest(raw)


def reconstruct(v, compressed, expected_digest, *, refit=False):
    raw = lzma.decompress(compressed)
    require(digest(raw) == expected_digest, "uncompressed fits")
    saved = json.loads(raw)
    require(canonical(saved) == raw, "canonical encoding")
    f = search.fields(v)
    c = search.calendar(f)
    test = search.batch(v, f, c)
    edges = [None if e is None else tuple(np.array(row) for row in e) for e in saved["edges"]]
    require(len(edges) == len(test.parents), "all edge pairs")
    before = check.arrays(*test)
    if refit:
        for a, b in zip(app.fit(test), edges, strict=True):
            if a is None or b is None:
                require(a is b, "fit presence")
            else:
                require(check.arrays(*a) == check.arrays(*b), "independent Astropy fits")
    r = search.finish(test, c, edges, len(f.parents))
    verify(v, r)
    require(check.arrays(*test) == before, "replay mutated input")
    require(archive(r)[1] == expected_digest, "replayed decisions and credits")
    return r
