"""Replay each accepted H.E.S.S. likelihood against the installed Gammapy method."""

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
from rastropy import _gammapy_fits as g


def array(a):
    return type(a), a.dtype.str, a.shape, a.strides, a.flags.num, a.tobytes()


def prediction(ev):
    m = ev._compute_npred
    return (
        type(m),
        type(m.geom),
        m.geom.data_shape,
        str(m.unit),
        repr(m.meta),
        m is ev._computation_cache,
        m.geom is ev._computation_cache.geom,
        np.shares_memory(m.data, ev._computation_cache.data),
        array(m.data),
        array(ev._cached_parameter_values),
        array(ev._cached_parameter_values_previous),
        array(ev._computation_cache.data),
    )


def main():
    data.conf.allow_internet = False
    iers.conf.auto_download = False
    iers.conf.auto_max_age = None
    source = check(Path(os.environ["GAMMAPY_DATA"]))
    prepare, evaluate = g._prepare, g._Trial.run
    cases = Counter()
    trace = hashlib.sha256()
    samples = {}

    def link(dataset, expected):
        plan = prepare(dataset, expected)
        if plan is not None:
            plan.dataset = dataset
        return plan

    def compare(plan):
        ev = plan.ev
        before = vars(ev).copy()
        old = ev._compute_npred
        old_data = old.data
        v = plan.p.value
        actual = evaluate(plan)
        if actual is None:
            return None
        state = prediction(ev)
        after = vars(ev).copy()
        new_data = old.data
        # Restore both the dictionary and the recycled map's original array.
        old.data = old_data
        vars(ev).clear()
        vars(ev).update(before)
        expected = g._SUM.__func__(g._W, plan.dataset)
        assert type(actual) is type(expected) is np.float64
        assert actual.tobytes() == expected.tobytes()
        assert prediction(ev) == state
        assert ev._computation_cache is plan.template
        assert ev._cached_parameter_values_previous is plan.previous
        old.data = new_data
        vars(ev).clear()
        vars(ev).update(after)
        bins = len(plan.mask)
        label = f"{bins} bins, " + ("negative" if v < 0 else "positive")
        cases[label] += 1
        trace.update(np.array([v, plan.anchor, actual]).tobytes())
        trace.update(ev._compute_npred.data.tobytes())
        if bins not in samples and plan.mask.any():
            samples[bins] = dict(
                template=plan.columns[0].tolist(),
                on=plan.columns[1].tolist(),
                off=plan.columns[2].tolist(),
                alpha=plan.columns[3].tolist(),
                mask=plan.mask.tolist(),
                anchor=float(plan.anchor),
                norm=v,
                value=float(actual),
            )
        return actual

    with (
        patch.object(g, "_prepare", link),
        patch.object(g._Trial, "run", compare),
        warnings.catch_warnings(record=True) as log,
        rt.capture_dispatch() as audit,
        rt.accelerate_gammapy_sensitivity(),
        rt.accelerate_gammapy_covariance(),
        rt.accelerate_gammapy_fits(),
    ):
        env = runpy.run_path(str(source), run_name="__main__")
    assert sum(cases.values()) == audit[g._OP, "rust", "profile"] > 0
    result = dict(
        native=hashlib.sha256(Path(g._native.__file__).read_bytes()).hexdigest(),
        dispatch={"|".join(k): n for k, n in audit.items()},
        cases=cases,
        trace=trace.hexdigest(),
        examples=samples,
        warnings=seen(log),
        fits=[float(env[k].total_stat) for k in ("result_joint", "result_stacked")],
    )
    Path("audit.json").write_text(
        json.dumps(result, sort_keys=True, allow_nan=False, indent=2) + "\n"
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main()
