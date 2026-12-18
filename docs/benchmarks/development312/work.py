"""Observed solar absorption profiles and nonlinear fits with the public Astropy API."""

import hashlib
import json
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from astropy.modeling import fitting
from astropy.modeling.models import Gaussian1D

from benchmarks.spectroscopy import ATLAS, SIZES, _verified
from docs.benchmarks.development275.schedule import require

TIERS = ("medium", "large", "super")
CASES = ("profile", "jacobian", "broad", "fit")
WIDTH = 8192
# The minimum normalized flux in the observed 15220..15255 cm^-1 band.
PEAK = 1552066
BATCH = {"medium": 128, "large": 16, "super": 2}


def prepare(raw, output):
    import io

    original = _verified(raw, "solar atlas", 168904949, ATLAS)
    data = np.loadtxt(io.BytesIO(original), usecols=(0, 1))
    require(data.shape == (4057462, 2) and np.isfinite(data).all(), "solar rows")
    x, flux = data.T
    band = (x > 15220) & (x < 15255)
    require(np.all(np.diff(x) > 0) and np.flatnonzero(band)[flux[band].argmin()] == PEAK, "axis")
    np.save(output, data.T.copy(), allow_pickle=False)


def inputs(file, tier):
    data = np.load(file, mmap_mode="r", allow_pickle=False)
    n = SIZES[tier]
    start = max(0, PEAK - n // 2)
    x, y = (a[start : start + n] for a in data)
    require(x.size == y.size == n and np.isfinite(x).all() and np.isfinite(y).all(), "input")
    x.flags.writeable = y.flags.writeable = False
    return x, y, (float(1 - data[1, PEAK]), float(data[0, PEAK]), 0.2)


def update(h, value):
    if isinstance(value, (np.ndarray, np.generic)):
        a = np.asarray(value)
        require(not a.dtype.hasobject, "object array")
        update(h, (type(value).__name__, a.shape, a.strides, a.dtype.str, a.flags.num))
        h.update(a.tobytes())
    elif isinstance(value, (tuple, list)):
        h.update(f"{type(value).__name__}{len(value)}:".encode())
        for v in value:
            update(h, v)
    elif isinstance(value, dict):
        update(h, sorted(value.items()))
    elif value is None or type(value) in (int, float, bool, str):
        h.update(json.dumps(value, allow_nan=False).encode() + b"\n")
    else:
        raise TypeError(type(value))


def digest(*values):
    h = hashlib.sha256()
    update(h, values)
    return h.hexdigest()


def fit_lines(x, flux):
    # Keep a short last segment in the preceding window. Every row participates.
    count = x.size // WIDTH
    results = []
    for j in range(count):
        start = j * WIDTH
        end = (j + 1) * WIDTH if j + 1 < count else x.size
        depth = 1.0 - flux[start:end]
        trim = depth.size // 8
        peak = trim + depth[trim:-trim].argmax()
        center = x[start + peak]
        offset = x[start:end] - center
        initial = Gaussian1D(
            amplitude=max(float(depth[peak]), 0.01),
            mean=0.0,
            stddev=0.2,
            bounds={"amplitude": (0.0, 2.0), "mean": (-1.0, 1.0), "stddev": (0.01, 1.5)},
        )
        fitter = fitting.TRFLSQFitter()
        fitted = fitter(initial, offset, depth, maxiter=80)
        results.append(
            (center, initial.parameters, fitted.parameters, depth - fitted(offset), fitter.fit_info)
        )
    return results


def exercise(case, arrays, tier, enabled, trace=False):
    x, flux, params = arrays
    count = 1 if case == "fit" else BATCH[tier]
    before = digest(x, flux, params)
    slots = tuple(vars(Gaussian1D)[k] for k in ("evaluate", "fit_deriv"))
    if enabled:
        import rastropy

    if case == "broad":
        params = (*params[:2], float(x[-1] - x[0]) / 4)
    if case != "fit":
        model = Gaussian1D(*params)
    with (
        warnings.catch_warnings(record=True) as seen,
        rastropy.capture_dispatch() if enabled and trace else nullcontext({}) as calls,
    ):
        warnings.simplefilter("always")
        t = time.perf_counter_ns()
        cpu = time.process_time_ns()
        with rastropy.accelerate_gaussians() if enabled else nullcontext() as scope:
            if case == "fit":
                result = fit_lines(x, flux)
            elif case == "jacobian":
                for _ in range(count):
                    result = model.fit_deriv(x, *params)
            else:
                for _ in range(count):
                    result = model(x)
        cpu = time.process_time_ns() - cpu
        elapsed = time.perf_counter_ns() - t
    require(slots == tuple(vars(Gaussian1D)[k] for k in ("evaluate", "fit_deriv")), "restoration")
    require(before == digest(*arrays), "input mutation")
    notices = [(w.category.__module__, w.category.__name__, str(w.message)) for w in seen]
    solver = {}
    if case == "fit":
        solver = {
            "windows": len(result),
            "successes": sum(int(row[-1].success) for row in result),
            "nfev": sum(int(row[-1].nfev) for row in result),
            "njev": sum(int(row[-1].njev) for row in result),
            "samples": sum(row[3].size for row in result),
        }
        require(solver["samples"] == len(x) and solver["windows"] == len(x) // WIDTH, "coverage")
    else:
        result = (model.parameters, result)
    route = {}
    if enabled:
        require(scope.restored and not scope.active, "unfinished scope")
        route = dict(
            lines=scope.lines,
            derivatives=scope.derivatives,
            fallbacks=scope.fallbacks,
            calls={"|".join(k): v for k, v in calls.items()},
        )
    return dict(
        wall=elapsed,
        cpu=cpu,
        count=count,
        digest=digest(result, notices),
        warnings=len(notices),
        solver=solver,
        route=route,
    )


if __name__ == "__main__":
    import sys

    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
