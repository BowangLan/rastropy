"""Audit a streamed Astropy periodogram without retaining the full set of results."""

import base64
import hashlib
import zlib
from contextlib import nullcontext
from itertools import combinations

import numpy as np
from astropy.timeseries import BoxLeastSquaresResults

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import SCIENCE, digest
from examples import double_wd_search as app

SMALL = 32


def state(model, *inputs):
    def item(a):
        if a is None:
            return None
        return (id(a), id(a.base), a.shape, a.strides, a.dtype, a.flags.num, digest(a.tobytes()))

    return [(k, item(a)) for k, a in vars(model).items()], [item(a) for a in inputs]


def accumulate(streams, result, inputs):
    """Only the power and period are assigned at a no-fit index in stock Astropy."""
    p = inputs[2]
    require(
        type(result) is BoxLeastSquaresResults and set(result) == {"objective", *SCIENCE},
        "result fields",
    )
    require(type(result.objective) is str and result.objective == "snr", "objective")
    arrays = [result[k] for k in SCIENCE]
    for a in arrays:
        require(
            type(a) is np.ndarray and a.shape == p.shape and a.dtype == np.float64, "vector type"
        )
        require(a.strides == (8,) and a.flags.num == 1287 and a.base is None, "storage")
        require(not any(np.shares_memory(a, arg) for arg in inputs), "input alias")
    require(not any(np.shares_memory(a, b) for a, b in combinations(arrays, 2)), "output alias")
    require(p.tobytes() == result.period.tobytes(), "trial periods")
    missing = np.isneginf(result.power)
    require(np.array_equal(~missing, np.isfinite(result.power)), "power sentinel")
    n = int(missing.sum())
    for key in SCIENCE:
        value = result[key]
        if key not in ("period", "power"):
            if n:
                safe = np.full_like(value, -np.inf)
                np.copyto(safe, value, where=~missing)
                value = safe
            require(np.array_equal(~missing, np.isfinite(value)), "finite fitted values")
        streams[key].update(value)
    return n


def members(model, t, points):
    """Use Astropy for the first and last window in each bounded block of equal maxima."""
    h = hashlib.sha256()
    first = None
    for start in range(0, len(points), 256):
        block = points[start : start + 256]
        p, center, width = (block[:, i, None] for i in (1, 2, 3))
        half = p / 2
        mask = np.abs((t - center + half) % p - half) < width / 2
        for j in (0, -1):
            oracle = model.transit_mask(t, p[j, 0], width[j, 0], center[j, 0])
            require(
                type(oracle) is np.ndarray
                and oracle.dtype == np.bool_
                and np.array_equal(oracle, mask[j]),
                "Astropy mask",
            )
        if start == 0:
            first = dict(inside=int(mask[0].sum()), mask=digest(mask[0]))
        h.update(np.packbits(mask, bitorder="little", axis=1))
    require(first is not None, "no maxima")
    return first | {"masks": h.hexdigest()}


def fit_band(model, t, x, key, api, *, practice=False, limit=app.BATCH):
    total, df, widths = app.grid(key, float(t[-1]))
    count = min(SMALL, total) if practice else total
    streams = {k: hashlib.sha256() for k in SCIENCE}
    best = None
    ties = []
    invalid = calls = 0
    scope = api.accelerate_transit_search(workers=1) if api else nullcontext()
    with scope:
        for start, end in app.batches(count, limit):
            p = app.periods(key, df, np.arange(start, end))
            inputs = t, x, p, widths
            before = state(model, *inputs)
            result = app.power(model, p, widths)
            calls += 1
            require(before == state(model, *inputs), "argument or model mutation")
            invalid += accumulate(streams, result, inputs)
            current = app.peak(result, key, start)
            if current is None:
                continue
            selected = app.choose(best, current)
            if selected is not best:
                ties.clear()
                best = selected
            if current["power"] == best["power"]:
                ids = np.flatnonzero(result.power == current["power"])
                ties.append(
                    np.column_stack(
                        (
                            start + ids,
                            result.period[ids],
                            result.transit_time[ids],
                            result.duration[ids],
                        )
                    )
                )
    require(best is not None, "no finite power in band")
    points = np.concatenate(ties).astype("<f8", copy=False)
    require(points[0, 0] == best["index"], "first winner")
    route = dict(calls=calls, accepted=0, declined=0, workers=0)
    if api:
        require(scope.restored and scope.accepted + scope.declined == calls, "dispatch accounting")
        route.update(accepted=scope.accepted, declined=scope.declined, workers=scope.last_workers)
    before = state(model, t, x)
    masks = members(model, t, points)
    require(before == state(model, t, x), "mask mutation")
    record = dict(
        count=count,
        df=df,
        widths=widths.tolist(),
        peak=best,
        no_fit=invalid,
        fields={k: h.hexdigest() for k, h in streams.items()},
        maxima=len(points),
        points=base64.b64encode(zlib.compress(points.tobytes())).decode(),
        **masks,
    )
    return record, route
