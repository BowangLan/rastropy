"""Check exact time-series observables on a native host without using x86-64 data as truth."""

import argparse
import hashlib
import json
import platform
import sys
import warnings
from collections import Counter
from pathlib import Path

import astropy
import numpy as np
from astropy.stats import bayesian_blocks
from astropy.stats.bayesian_blocks import Events, PointMeasures
from astropy.timeseries import BoxLeastSquares
from astropy.timeseries.periodograms.bls import _impl, methods
from astropy.utils import data

import rastropy as rt
from rastropy import _native
from rastropy.stats import bayesian_blocks as fast

SEED = 3932026


def sha(payload):
    return hashlib.sha256(payload).hexdigest()


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def layout(x):
    return [
        type(x).__name__,
        x.dtype.str,
        list(x.shape),
        list(x.strides),
        x.flags.num,
        type(x.base).__name__,
    ]


def describe(x):
    return [layout(x), sha(x.tobytes())]


def bindings():
    return Events.fit, PointMeasures.fit, methods.bls_impl, _impl.bls_impl, BoxLeastSquares.power


def blocks():
    rng = np.random.default_rng(SEED)
    rows = []
    for n in (2, 7, 15, 32, 33, 64, 257, 1049, 4096):
        t = np.cumsum(rng.uniform(0.4, 3, n))
        dy = rng.uniform(0.7, 1.4, n)
        for mode in ("quiet", "dip", "events"):
            x = rng.normal(0, dy)
            if mode == "dip":
                x[n // 3 : n // 3 + max(1, n // 20)] -= 4
            args = (t,) if mode == "events" else (t, x, dy)
            kw = {"fitness": "events" if mode == "events" else "measures", "p0": 0.05}
            before = list(map(describe, args))
            expected = describe(bayesian_blocks(*args, **kw))
            check(before == list(map(describe, args)), "reference changed inputs")
            with rt.capture_dispatch(details=True) as direct:
                answer = describe(fast(*args, **kw))
            check(before == list(map(describe, args)), "direct mutation")
            with rt.capture_dispatch(details=True) as scoped, rt.accelerate_bayesian_blocks():
                alternate = describe(bayesian_blocks(*args, **kw))
            check(before == list(map(describe, args)), "scope mutation")

            def records(value):
                return [[*k, v] for k, v in value.items()]

            rows.append(
                dict(
                    n=n,
                    mode=mode,
                    stock=expected,
                    direct=answer,
                    scope=alternate,
                    direct_route=records(direct),
                    scope_route=records(scoped),
                    matched=answer == alternate == expected,
                )
            )
    return rows


def inputs(i):
    rng = np.random.default_rng([SEED, i])
    n = (32, 65, 128, 257, 1024, 1599)[i % 6]
    t = np.sort(rng.uniform(0, 530, n))
    err = rng.uniform(0.02, 0.11, n) if (i // 6) % 2 else None
    y = 1 + rng.normal(0, 0.05, n) - 0.21 * ((t % 0.0427) < 0.003)
    if i in (0, 24):
        t = np.arange(n, dtype=float)
    periods = np.linspace(0.0101, 0.1, 67)
    if i in (0, 24):
        periods[0] = 1.0
    widths = np.geomspace(0.0005, 0.007, (1, 4, 13)[(i // 2) % 3])
    return (
        (t, y, err, periods, widths),
        ("likelihood" if i < 24 else "snr"),
        (5, 10, 17, 23)[(i // 3) % 4],
    )


def observation(model, t, p, w, objective, over):
    answer = model.power(p, w, objective=objective, method="fast", oversample=over)
    k = int(np.argmax(answer.power))
    check(np.isfinite(answer.power[k]), "no peak")
    mask = model.transit_mask(t, answer.period[k], answer.duration[k], answer.transit_time[k])
    return answer, k, mask


def compare(ref, candidate):
    a, i, left = ref
    b, j, right = candidate
    check(type(a) is type(b) and list(a) == list(b) and a.objective == b.objective, "result")
    valid = np.isfinite(a.power)
    check(np.all(valid | np.isneginf(a.power)), "invalid reference")
    other = np.isfinite(b.power)
    check(np.all(other | np.isneginf(b.power)), "invalid candidate")
    diff = {}
    for key in a:
        if key == "objective":
            continue
        x, y = a[key], b[key]
        check(layout(x) == layout(y) and x.dtype == np.dtype("f8"), "array layout")
        # A no-fit has defined period and power, but six unspecified auxiliary slots.
        if key not in ("period", "power"):
            x, y = x[valid & other], y[valid & other]
        where = np.flatnonzero(x.view("u8") != y.view("u8"))
        if len(where):
            q = int(where[0])
            diff[key] = dict(n=len(where), stock=float(x[q]).hex(), rust=float(y[q]).hex())
    mask_equal = describe(left) == describe(right)
    return dict(
        trials=len(valid),
        missing=int((~valid).sum()),
        different=diff,
        same_mask=mask_equal,
        same_index=i == j,
        matched=i == j and mask_equal and not diff,
    )


def searches():
    cases = []
    for i in range(48):
        (t, x, dy, p, w), objective, over = inputs(i)
        arrays = [t, x, p, w] if dy is None else [t, x, dy, p, w]
        before = list(map(describe, arrays))
        model = BoxLeastSquares(t, x, dy)
        prior = bindings()
        a = observation(model, t, p, w, objective, over)
        with (
            rt.capture_dispatch(details=True) as records,
            rt.accelerate_transit_search(workers=1) as scope,
        ):
            b = observation(model, t, p, w, objective, over)
        check(bindings() == prior and before == list(map(describe, arrays)), "BLS state")
        check(scope.restored, "scope not restored")
        cases.append(
            dict(
                case=i,
                observations=len(t),
                weighted=dy is not None,
                objective=objective,
                oversample=over,
                durations=len(w),
                accepted=scope.accepted,
                declined=scope.declined,
                route=[[*k, v] for k, v in records.items()],
                **compare(a, b),
            )
        )
    return cases


def run():
    data.conf.allow_internet = False
    versions = [platform.python_version(), astropy.__version__, np.__version__]
    check(versions[1:] == ["7.2.4", "2.4.6" if sys.version_info.minor == 11 else "2.5.5"], "stack")
    engine = Path(_native.__file__).resolve()
    check(engine.is_relative_to(Path(sys.prefix).resolve()), "wrong binary")
    prior = bindings()
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        curves = blocks()
        check(prior == bindings(), "Bayesian Blocks state")
        grids = searches()
        check(prior == bindings(), "transit search state")
    return dict(
        platform=platform.platform(),
        machine=platform.machine(),
        versions=versions,
        build=_native.build_info(),
        extension=sha(engine.read_bytes()),
        bls=sha(Path(_impl.__file__).read_bytes()),
        probe=sha(Path(__file__).read_bytes()),
        warnings=[[n.category.__name__, str(n.message)] for n in notes],
        curves=curves,
        grids=grids,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("destination", type=Path)
    args = cli.parse_args()
    doc = run()
    with args.destination.open("xb") as out:
        out.write(
            json.dumps(doc, sort_keys=True, allow_nan=False, separators=(",", ":")).encode() + b"\n"
        )
    print("Blocks", Counter((x["direct_route"][0][1], x["matched"]) for x in doc["curves"]))
    print("Grids", Counter((x["accepted"], x["matched"]) for x in doc["grids"]))
    print("Fields", Counter(k for x in doc["grids"] for k in x["different"]))
    print("Warnings", doc["warnings"])
    check(
        not doc["warnings"] and all(row["matched"] for row in doc["curves"] + doc["grids"]),
        "time series disagreement",
    )
