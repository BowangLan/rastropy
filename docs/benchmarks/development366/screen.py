"""Check compiled panel values and rejection near actual SciPy split points."""

import json
import warnings
from collections import Counter
from hashlib import sha256

import numpy as np
from astropy.cosmology import LambdaCDM
from scipy.integrate import quad

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from rastropy import _curved_distances as kernel

MODELS = (
    (0.15, 0.85),
    (0.16, 0.70),
    (0.2, 0.82),
    (0.3, 0.65),
    (0.3, 0.75),
    (0.4, 0.735),
    (0.5, 0.45),
    (0.5, 0.6),
)


def integrate(fn, z):
    trial = quad(fn, 0.0, float(z), full_output=True)
    require(len(trial) == 3, "quad warning or failure")
    val, error, info = trial
    require(error <= 1.49e-8 * max(1, abs(val)), "tolerance")
    if z == 0:
        require(val.hex() == (0.0).hex() and error == info["neval"] == info["last"] == 0, "zero")
        return val, 0
    require(info["neval"] == 42 * info["last"] - 21, "panel count")
    return val, info["neval"]


def threshold_points(fn):
    # Discover every transition visible on this grid. The stopping
    # decision need not be monotone as a function of the endpoint.
    x = np.linspace(0.0, 6.0, 121)
    # Treat the zero-width special case separately from the panel decisions.
    x[0] = 1e-9
    steps = [integrate(fn, q)[1] for q in x]
    for i in np.flatnonzero(np.diff(steps)):
        lo, hi = x[i : i + 2]
        for _ in range(64):
            mid = (lo + hi) / 2
            if not lo < mid < hi:
                break
            if integrate(fn, mid)[1] == steps[i]:
                lo = mid
            else:
                hi = mid
        require(np.nextafter(lo, 6.0) == hi and 1e-3 < lo < 5.999, "transition")
        yield from (
            lo - 1e-4,
            lo - 1e-6,
            lo - 1e-8,
            np.nextafter(lo, 0.0),
            lo,
            hi,
            np.nextafter(hi, 6.0),
            hi + 1e-8,
            hi + 1e-6,
            hi + 1e-4,
        )


def check_batch(args, kind, z, ref, counts, totals):
    before = z.tobytes()
    result = rt._native.curved_integral_grid(z, *args, kind)
    require(z.tobytes() == before, "source changed")
    if result is None and len(z) > 1:
        totals["declined_batches"] += 1
        cut = len(z) // 2
        for part in (slice(None, cut), slice(cut, None)):
            check_batch(args, kind, z[part], ref[part], counts[part], totals)
    elif result is None:
        totals["declined_words"] += 1
    else:
        require(result.shape == z.shape and result.dtype == z.dtype, "layout")
        require(result.tobytes() == ref.tobytes(), f"unequal bytes {args} {kind}")
        require(not np.shares_memory(result, z), "alias")
        require(max(counts) <= 63, "accepted a longer integral")
        totals["equal_zero"] += counts.count(0)
        totals["equal_21"] += counts.count(21)
        totals["equal_63"] += counts.count(63)


def run():
    require(kernel._SUPPORTED and kernel._live() and kernel._calibrated(), "unqualified runtime")
    rng = np.random.default_rng(3662026)
    fixed = np.r_[
        [-0.0, 0.0, 1e-9, np.nextafter(1e-9, 1.0), 1.0, np.nextafter(6.0, 0.0), 6.0],
        np.linspace(0.00001, 6.0, 4096),
        np.geomspace(1e-9, 6.0, 2048),
        rng.uniform(1e-9, 6.0, 4096),
        rng.uniform(1e-9, 6.0, 2048).astype("f4"),
    ]
    totals = Counter()
    digest = sha256()
    for temp in (0.0, 2.7255):
        for om, ode in MODELS:
            model = LambdaCDM(70.0, om, ode, Tcmb0=temp)
            raw = model._inv_efunc_scalar_args
            args = (*raw, 0.0)[:4]
            for kind, fn in enumerate(
                (
                    lambda x, m=model, a=raw: m._inv_efunc_scalar(x, *a),
                    model._lookback_time_integrand_scalar,
                    model._abs_distance_integrand_scalar,
                )
            ):
                close = list(threshold_points(fn))
                z = np.r_[fixed, close]
                values, steps = zip(*(integrate(fn, q) for q in z), strict=True)
                expected = np.asarray(values)
                for col in (z, expected):
                    digest.update(col.tobytes())
                rejected = totals["declined_words"]
                check_batch(args, kind, z, expected, steps, totals)
                declined = totals["declined_words"] != rejected
                totals["cases"] += 1
                totals["threshold_words"] += len(close)
                totals["total"] += len(z)
                # One ambiguous endpoint must defer the entire mixed vector.
                if close or declined:
                    method = getattr(model, kernel._NAMES[kind])
                    inputs = (0.0, z) if kind == 0 else (z,)
                    with rt.capture_dispatch() as calls, rt.accelerate_curved_distances():
                        output = method(*inputs)
                    # A previously bound method keeps its original binding.
                    require(not calls and output.tobytes() == expected.tobytes(), "original")
                    with rt.capture_dispatch() as calls, rt.accelerate_curved_distances():
                        output = getattr(model, kernel._NAMES[kind])(*inputs)
                    require(output.tobytes() == expected.tobytes(), "mixed public result")
                    require(
                        [(k[1], n) for k, n in calls.items()]
                        == [("astropy" if declined else "rust", 1)],
                        "whole mixed vector route",
                    )
                    totals["whole_fallbacks"] += sum(
                        v for k, v in calls.items() if k[1] == "astropy"
                    )
    require(totals["equal_21"] > 300_000 and totals["equal_63"] > 10_000, "both branches")
    require(totals["declined_words"] > 0 and totals["whole_fallbacks"] > 0, "deferral")
    require(
        totals["total"]
        == sum(totals[k] for k in ("equal_zero", "equal_21", "equal_63", "declined_words")),
        "coverage",
    )
    print(json.dumps({**totals, "inputs_and_reference": digest.hexdigest()}, sort_keys=True))


if __name__ == "__main__":
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        run()
