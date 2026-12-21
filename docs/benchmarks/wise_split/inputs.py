"""Project each original WISE visit onto two disjoint groups of accepted exposures."""

import json
import math
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from typing import NamedTuple

import numpy as np

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.infrared_controls import sample
from docs.benchmarks.infrared_survey import audit, check, convert, photometry
from examples import infrared_search as app

HERE = Path(__file__).resolve().parent
METHOD = "112b4e5cb8fa40e8452424a2a8388fb68147fc75101fe4c26d832c83e539cbb7"
POWER = "e15f0ec3e8f3efdd8179d30094375d92726eae80164d6edef00589ba33cf4948"
ORIGINAL = "e95246a3b8b2a1e0017768f9d3194cb3a6f1fd68f9e47190441bb17ed7a6c01b"
SPLITS = ("alternate", "early", *(f"random{i:02d}" for i in range(32)))


class Curve(NamedTuple):
    data: app.Visits
    ids: np.ndarray


class Sample(NamedTuple):
    full: Curve
    restricted: Curve
    rows: np.ndarray
    dates: np.ndarray
    flux: np.ndarray
    errors: np.ndarray


def eligible(visits):
    """Keep original positions even when neighboring visits are ineligible."""
    index = np.arange(len(visits.times)) - np.repeat(visits.offsets[:-1], np.diff(visits.offsets))
    full = Curve(visits, index)
    good = visits.counts >= 6
    # Start a new offset array at zero, including repeated offsets for empty sources.
    offsets = np.r_[0, np.cumsum(good)][visits.offsets]
    kept = app.Visits(
        visits.parents,
        offsets,
        visits.times[good],
        visits.flux[:, good].copy(),
        visits.errors[:, good].copy(),
        visits.counts[good],
    )
    return full, Curve(kept, index[good])


def sample_data(v, rows, selection, values):
    full, kept = eligible(v)
    group = selection.assignment[selection.clean]
    valid = np.flatnonzero(group >= 0)
    take = valid[v.counts[group[valid]] >= 6]
    src = selection.clean[take]
    require(len(src) == int(kept.data.counts.sum()), "available exposures")
    expected = np.repeat(np.flatnonzero(v.counts >= 6), kept.data.counts)
    require(np.array_equal(group[take], expected), "original visit order")
    sigma = np.stack([rows[k][src] for k in ("e1", "e2")])
    f = values[:, take].copy()
    return Sample(full, kept, src, rows["mjd"][src], f, f * (0.4 * math.log(10)) * sigma)


def load(*, scalar=False):
    record = sample.HERE / "evidence" / "inputs.json"
    require(sha(HERE / "METHOD.md") == METHOD and sha(record) == ORIGINAL, "study inputs")
    require(sha(HERE / "power.json") == POWER, "magnitude conversion")
    table = json.loads((HERE / "power.json").read_bytes())
    expected = json.loads(record.read_bytes())
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "input.fits"
        require(convert.build(path, *sample.source()) == expected["file"], "exposure table")
        parents, rows = app.read(path)
        fresh, sel = app.prepare(parents, rows)
        v = photometry.reconstruct(fresh, sel, rows, table)
        expected["visits"] = table["visits"]
        require(check.input_record(path, parents, rows, v, sel) == expected, "selection and visits")
    if scalar:
        audit.check_visits(rows, v, sel)
    f = photometry.expand(table, photometry.magnitudes(rows, sel.clean))
    return sample_data(v, rows, sel, f), (rows.tolist() if scalar else None)


def partition(counts, name):
    """Return two chronological sets of positions in the retained exposure array."""
    require(name in SPLITS, "split name")
    require(
        counts.ndim == 1 and counts.dtype == np.int64 and np.all(counts >= 6),
        "split requires six exposures",
    )
    edge = np.r_[0, np.cumsum(counts)]
    index = np.arange(edge[-1])
    pos = index - np.repeat(edge[:-1], counts)
    if name == "alternate":
        chosen = pos % 2 == 0
    elif name == "early":
        chosen = pos < np.repeat((counts + 1) // 2, counts)
    else:
        rng = np.random.default_rng([20261221, int(name[6:])])
        chosen = np.zeros(len(index), dtype=bool)
        for start, n in zip(edge[:-1], counts, strict=True):
            chosen[start + rng.permutation(int(n))[: (n + 1) // 2]] = True
    return index[chosen], index[~chosen]


def validate(counts, left, right):
    """Check coverage and sizes directly from positions, independently of the assignment."""
    edge = np.r_[0, np.cumsum(counts)]
    both = np.concatenate([left, right])
    require(
        both.dtype == np.int64 and np.array_equal(np.sort(both), np.arange(edge[-1])), "partition"
    )
    for p, sizes in ((left, (counts + 1) // 2), (right, counts // 2)):
        require(np.all(p[:-1] < p[1:]), "time order")
        actual = np.diff(np.searchsorted(p, edge))
        require(np.array_equal(actual, sizes) and np.all(actual >= 3), "balanced visits")


def coadd(dataset, positions, sizes):
    """Recompute the date and both coadds without redefining visit gaps."""
    v, ids = dataset.restricted
    if not len(sizes):
        require(len(positions) == len(v.times) == 0, "empty sample")
        return dataset.restricted
    require(
        len(sizes) == len(v.times) and len(positions) == int(sizes.sum()), "selected exposure count"
    )
    start = np.r_[0, np.cumsum(sizes[:-1])]
    group = np.repeat(np.arange(len(sizes)), sizes)

    def med(values):
        return app.group_medians(values, group, start, sizes)

    dates = med(dataset.dates[positions])
    values = []
    uncertainty = []
    for orig, sigma in zip(dataset.flux, dataset.errors, strict=True):
        f = orig[positions]
        s = sigma[positions]
        value = med(f)
        formal = np.sqrt(np.add.reduceat(s * s, start)) / sizes
        robust = 1.4826 * med(np.abs(f - value[group])) / np.sqrt(sizes)
        values.append(value)
        uncertainty.append(np.maximum(formal, robust))
    return Curve(
        app.Visits(
            v.parents, v.offsets, dates, np.stack(values), np.stack(uncertainty), sizes.copy()
        ),
        ids,
    )


def verify_coadd(rows, full, half, indices):
    """Recompute identifiers, times and photometry with scalar operations on the raw table."""
    original = full.data
    v = half.data
    require(np.array_equal(v.parents, original.parents), "parent order")
    pos = 0
    largest = [0.0, 0.0]
    for i, parent in enumerate(v.parents):
        a, b = original.offsets[i : i + 2]
        eligible_ids = [q for q, n in enumerate(original.counts[a:b]) if n >= 6]
        start, end = v.offsets[i : i + 2]
        require(half.ids[start:end].tolist() == eligible_ids, "original visit positions")
        for j in range(start, end):
            m = int(v.counts[j])
            batch = indices[pos : pos + m]
            require(len(batch) == m >= 3 and all(rows[k][0] == parent for k in batch), "half IDs")
            t = [rows[k][1] for k in batch]
            require(t == sorted(set(t)) and median(t) == v.times[j], "half time")
            for band, c in enumerate((8, 10)):
                target = audit.coadd(rows, batch, c)
                actual = (v.flux[band, j], v.errors[band, j])
                for k, (x, y) in enumerate(zip(target, actual, strict=True)):
                    err = abs(float(y) - x) / x
                    require(err <= 1e-12, "half photometry")
                    largest[k] = max(largest[k], err)
            pos += m
    require(pos == len(indices), "complete recomputation")
    return largest


def groups(dataset, name, rows=None):
    counts = dataset.restricted.data.counts
    a, b = partition(counts, name)
    validate(counts, a, b)
    for key, chosen, n in (("A", a, (counts + 1) // 2), ("B", b, counts // 2)):
        curve = coadd(dataset, chosen, n)
        indices = dataset.rows[chosen]
        err = (
            verify_coadd(rows, dataset.full, curve, indices.tolist()) if rows is not None else None
        )
        yield key, curve, indices, err
