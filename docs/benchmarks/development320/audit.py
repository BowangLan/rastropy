"""Observe every accelerated models read beside its exact Gammapy transition."""

import hashlib
import json
import os
import runpy
import warnings
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import numpy as np
from astropy.utils import data, iers
from worker import check, seen

import rastropy as rt
from rastropy import _gammapy_models as g
from rastropy import _native


def array(a):
    return a.dtype.str, a.shape, a.strides, a.flags.num, a.base is None, a.tobytes()


def inspect_inputs(ds):
    try:
        m = ds._datasets[0]._models._models[0]
        s = m._spectral_model
        if type(s) is not g.ScaleSpectralModel:
            return None
        p = s.norm
        matrices = [t._covariance for t in (ds, m, s)]
        buffers = [c._data for c in matrices]
        if not all(type(a) is np.ndarray and a.shape == (1, 1) for a in buffers):
            return None
        return m, s, p, p.error, matrices, buffers, [a.copy() for a in buffers]
    except (AttributeError, TypeError, IndexError):
        return None


def observe(ds, models, before):
    m, s, p, error, matrices, old, _ = before
    assert type(models) is g.DatasetModels and len(models) == 1 and models[0] is m
    assert all(x._covariance is c for x, c in zip((ds, m, s), matrices, strict=True))
    assert all(c.parameters[0] is p for c in [*matrices, models._covariance])
    assert models._covariance.data is old[0] is ds._covariance.data
    assert models._penalties is None and models._covar_file is None
    arrays = [*old, m._covariance.data, s._covariance.data, models._covariance._variance]
    assert not any(np.shares_memory(a, b) for i, a in enumerate(arrays) for b in arrays[:i])
    return (
        tuple(vars(models)),
        tuple(vars(models._covariance)),
        tuple(models.names),
        repr(models._background_models),
        type(p.error).__name__,
        float.hex(p.error),
        float.hex(error),
        [array(a) for a in arrays],
    )


def main():
    data.conf.allow_internet = iers.conf.auto_download = False
    iers.conf.auto_max_age = None
    source = check(Path(os.environ["GAMMAPY_DATA"]))
    original = g._lookup
    trace = hashlib.sha256()
    counts = Counter()

    def compare(ds):
        before = inspect_inputs(ds)
        actual = original(ds)
        if actual is None:
            return None
        assert before is not None
        snapshot = observe(ds, actual, before)
        m, s, p, error, matrices, old, saved = before
        # Reconstruct the pre-read state, preserving references to prior arrays.
        after = [m._covariance.data, s._covariance.data]
        p.error = error
        for c, a, v in zip(matrices, old, saved, strict=True):
            c._data = a
            a[...] = v
        with rt.use_backend("astropy"), warnings.catch_warnings(record=True) as issued:
            warnings.simplefilter("always")
            reference = g._MODELS.fget(ds)
        assert not issued and observe(ds, reference, before) == snapshot
        m._covariance._data, s._covariance._data = after
        counts[len(ds)] += 1
        trace.update(repr(snapshot).encode())
        return actual

    with (
        patch.object(g, "_lookup", compare),
        warnings.catch_warnings(record=True) as messages,
        rt.capture_dispatch() as log,
        rt.accelerate_gammapy_sensitivity(),
        rt.accelerate_gammapy_covariance(shared_model=True),
        rt.accelerate_gammapy_fits(),
    ):
        env = runpy.run_path(str(source), run_name="__main__")
    assert sum(counts.values()) == log[g._OP, "rust", "shared variance"] > 0
    report = dict(
        binary=hashlib.sha256(Path(_native.__file__).read_bytes()).hexdigest(),
        cases=counts,
        trace=trace.hexdigest(),
        dispatch={"|".join(k): v for k, v in log.items()},
        warnings=seen(messages),
        fits=[float(env[k].total_stat) for k in ("result_joint", "result_stacked")],
    )
    Path("audit.json").write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main()
