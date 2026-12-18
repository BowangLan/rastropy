"""Untimed shadow run of both covariance kernels against the installed methods."""

import hashlib
import json
import os
import warnings
from collections import Counter
from functools import lru_cache
from pathlib import Path

import numpy as np
from astropy.utils import data, iers
from gammapy.modeling import Covariance, Parameter, Parameters
from worker import check, seen, statements

import rastropy as rt
from rastropy import _gammapy_covariance as g


@lru_cache
def groups(n, indices):
    full = Parameters([Parameter(f"p{i}", 1) for i in range(n)])
    return full, Parameters([full[i] for i in indices])


def state(a):
    return a.shape, a.strides, a.flags.num, a.dtype.str, a.tobytes()


def main():
    data.conf.allow_internet = False
    iers.conf.auto_download = False
    iers.conf.auto_max_age = None
    source = check(Path(os.environ["GAMMAPY_DATA"]))
    env = {"__name__": "__main__", "__file__": str(source), "__package__": None}
    histogram = Counter()
    trace = hashlib.sha256()
    extract, update = g._EXTRACT, g._UPDATE

    def observe(name, idx, before, result):
        histogram[f"{name} {len(before)}x{len(idx)}"] += 1
        trace.update(repr((name, len(before), idx)).encode())
        trace.update(before.tobytes())
        trace.update(result.tobytes())

    def get(matrix, idx):
        sample = state(matrix)
        actual = extract(matrix, idx)
        if actual is not None:
            full, selected = groups(len(matrix), tuple(idx))
            expected = g._GET(Covariance(full, matrix), selected)
            assert state(matrix) == sample and state(actual) == state(expected.data)
            assert not np.shares_memory(matrix, actual)
            observe("read", idx, matrix, actual)
        return actual

    def put(matrix, child, idx):
        original = matrix.copy()
        part = state(child)
        accepted = update(matrix, child, idx)
        assert state(child) == part
        if accepted:
            full, selected = groups(len(matrix), tuple(idx))
            expected = Covariance(full, original.copy())
            assert g._SET(expected, Covariance(selected, child)) is None
            assert matrix.tobytes() == expected.data.tobytes()
            observe("write", idx, original, matrix)
        else:
            assert matrix.tobytes() == original.tobytes()
        return accepted

    g._EXTRACT, g._UPDATE = get, put
    try:
        with (
            warnings.catch_warnings(record=True) as notices,
            rt.capture_dispatch() as calls,
            rt.accelerate_gammapy_sensitivity(),
            rt.accelerate_gammapy_covariance(),
        ):
            for snippet in statements(source):
                exec(snippet, env)
    finally:
        g._EXTRACT, g._UPDATE = extract, update
    assert Covariance.get_subcovariance is g._GET
    assert Covariance.set_subcovariance is g._SET
    assert histogram and sum(histogram.values()) == sum(
        n
        for (name, backend, _), n in calls.items()
        if backend == "rust" and name.startswith("gammapy.Covariance.")
    )
    result = dict(
        files=g._FILES,
        native=hashlib.sha256(Path(g._native.__file__).read_bytes()).hexdigest(),
        calls={"|".join(k): v for k, v in calls.items()},
        cases=histogram,
        trace=trace.hexdigest(),
        fits=[float(env[k].total_stat) for k in ("result_joint", "result_stacked")],
        warnings=seen(notices),
        model=env["model_best_joint"].covariance.data.tolist(),
    )
    Path("audit.json").write_text(
        json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n"
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main()
