"""Prepared H.E.S.S. responses at several sizes, excluding model construction."""

import hashlib
import itertools
import json
import os
import resource
import sys
import time
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import host, require, sha

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "development317/audit.json"
SIZES = {"crab": (4, 6), "medium": (32, 128), "large": (256, 128), "super": (1024, 1024)}
ORDERS = ("ABC", *("".join(p) for p in itertools.permutations("ABC")))
COUNT = 100


def inputs(key):
    n, m = SIZES[key]
    raw = json.loads(SOURCE.read_bytes())["examples"]["6"]
    require(raw["anchor"] == 1.0 and raw["alpha"] == [1 / 12] * 6, "response")
    off, alpha, template = [
        np.resize(raw[k], n * m).reshape(n, m, 1, 1) for k in ("off", "alpha", "template")
    ]
    mask = ((np.arange(n * m) % 7) != 0).reshape(n, m, 1, 1)
    plan = (
        template.ravel(),
        (alpha * off).ravel(),
        np.ones(n),
        list(zip(off, alpha, mask, strict=True)),
        np.zeros((m, 1, 1)),
    )
    return plan, np.linspace(1.01, 2.0, COUNT)


def digest(*arrays):
    h = hashlib.sha256()
    for a in arrays:
        h.update(str((a.shape, a.strides, a.dtype.str)).encode())
        h.update(a.tobytes())
    return h.hexdigest()


def state(plan, x):
    t, b, a, inputs, zero = plan
    return digest(t, b, a, zero, x, *(r for col in inputs for r in col))


def reference(plan, x):
    """Independent NumPy predictions, original WStat and original scalar significance."""
    from gammapy.stats.fit_statistics import wstat
    from gammapy.stats.utils import ts_to_sigma_sensitivity

    template, bkg, anchor, inputs, zero = plan
    signal = template.reshape(len(inputs), -1)
    result = []
    for v in x:
        prediction = (0.0 + signal * (v / anchor)[:, None]).reshape(-1, *zero.shape)
        counts = prediction + bkg.reshape(prediction.shape)
        totals = []
        for null in (False, True):
            total = 0.0
            for i, (off, alpha, mask) in enumerate(inputs):
                terms = wstat(counts[i], off, alpha, zero if null else prediction[i])
                total += np.sum(np.nan_to_num(terms)[mask])
            totals.append(total + 0.0)
        ts = totals[1] - totals[0]
        result.append((ts, ts_to_sigma_sensitivity(ts)))
    return np.asarray(result)


def run(tier, path):
    import gammapy
    import scipy

    from rastropy import _gammapy_grid as grid
    from rastropy import _gammapy_sensitivity as scalar
    from rastropy import _native

    info = host()
    require(
        _native.build_info()["profile"] == "release" and scalar._profile() and grid.available(),
        "profile",
    )
    plan, x = inputs(tier)
    before = state(plan, x)
    expected = reference(plan, x)
    check = expected[0, 0]
    require(
        np.all(np.isfinite(expected[:, 0])) and not np.any(np.isnan(expected[:, 1])), "reference"
    )
    expected_digest = digest(expected)
    records = []

    def single():
        result = []
        for v in x:
            value = scalar._statistic(plan, float(v))
            result.append((value, grid._SIGMA(value)))
        return np.asarray(result)

    def batch():
        entries = grid.prepare(plan, x, float(x[0]), check)
        require(entries is not None and len(entries) == COUNT, "declined")
        return np.asarray([entries[float(v)] for v in x])

    for order in ORDERS:
        samples = {}
        for arm in order:
            f = batch if arm == "C" else single
            cpu = time.process_time_ns()
            wall = time.perf_counter_ns()
            values = f()
            elapsed = time.perf_counter_ns() - wall
            used = time.process_time_ns() - cpu
            checksum = digest(values)
            require(
                state(plan, x) == before and checksum == expected_digest, "values or input mutation"
            )
            samples[arm] = [elapsed, used, checksum]
        records.append(dict(order=order, samples=samples))
        print(tier, len(records), order, [v[0] for v in samples.values()], flush=True)
    report = dict(
        tier=tier,
        shape=(*SIZES[tier], COUNT),
        host=info,
        job=os.environ.get("GITHUB_RUN_ID"),
        packages=[gammapy.__version__, np.__version__, scipy.__version__],
        native=sha(Path(_native.__file__)),
        source=sha(SOURCE),
        inputs=before,
        expected=expected_digest,
        records=records,
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        files={k: sha(HERE / k) for k in ("scaling.py", "SCALING.md")},
    )
    require(info == host(), "host changed")
    with path.open("x") as dst:
        dst.write(json.dumps(report, sort_keys=True, allow_nan=False) + "\n")


if __name__ == "__main__":
    run(sys.argv[1], Path(sys.argv[2]))
