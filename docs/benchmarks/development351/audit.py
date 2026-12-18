"""Observe completed Minuit trials without changing the solver or its objective."""

import contextlib
import hashlib
import json
import os
import sys
import warnings
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))

from docs.benchmarks.development320.worker import check, seen, statements  # noqa: E402
from docs.benchmarks.development333.audit import array, digest, map_state, matrices  # noqa: E402


def observe(arm):
    from astropy.utils import data, iers
    from gammapy.datasets import Datasets
    from gammapy.modeling import Fit
    from gammapy.modeling.iminuit import MinuitLikelihood
    from gammapy.modeling.models import ScaleSpectralModel

    data.conf.allow_internet = False
    iers.conf.auto_download = False
    iers.conf.auto_max_age = None
    assert "rastropy" not in sys.modules
    source = check(Path(os.environ["GAMMAPY_DATA"]))
    env = dict(__name__="__main__", __file__=str(source), __package__=None)
    original = Datasets.stat_sum
    methods = {Fit.optimize.__code__}
    objective = MinuitLikelihood.fcn.__code__
    if arm == "current":
        sys.path.insert(0, str(ROOT / "src"))
        import rastropy as rt
        from rastropy import _native

        assert _native.build_info()["profile"] == "release"
    retained = {}
    rows = []
    held = None
    searches = []

    def begin(code, offset):
        nonlocal held
        frame = sys._getframe(1)
        ds = frame.f_locals["datasets"]
        if type(ds) is not Datasets or len(ds) != 4:
            return
        if not isinstance(ds[0]._models[0].spectral_model, ScaleSpectralModel):
            return
        assert held is None
        evs = [next(iter(d.evaluators.values())) for d in ds]
        saved = [vars(e).get("_compute_npred") for e in evs]
        held = (ds, evs, matrices(ds), saved)
        searches.append([i, code.co_name, len(rows)])

    def finish(code, offset, result):
        nonlocal held
        if held is None:
            return
        if code in methods:
            held = None
            searches[-1].append(len(rows))
            return
        frame = sys._getframe(1)
        ds, evs, old, saved = held
        likelihood = frame.f_locals["self"]
        assert type(likelihood) is MinuitLikelihood
        retained[id(likelihood)] = (likelihood, ds)
        p = ds[0]._models[0].spectral_model.norm
        cov = matrices(ds)
        cache = []
        for ev, previous in zip(evs, saved, strict=True):
            m = vars(ev).get("_compute_npred")
            cache.append(
                [
                    map_state(m),
                    map_state(ev._computation_cache),
                    m is ev._computation_cache,
                    m is previous,
                    map_state(previous),
                    array(ev._cached_parameter_values),
                    array(ev._cached_parameter_values_previous),
                ]
            )
        rows.append(
            dict(
                trial=[array(p.value), array(p.factor), array(p.error), p.frozen],
                total=array(result),
                maps=cache,
                covariance=[array(m) for m in [*old, *cov]],
                aliases=[x is y for x in old for y in cov],
            )
        )

    mon = sys.monitoring
    tool = 3
    mon.use_tool_id(tool, "Crab WStat audit")
    events = mon.events
    codes = [*methods, objective]
    with contextlib.ExitStack() as stack, warnings.catch_warnings(record=True) as log:
        calls = {}
        if arm == "current":
            calls = stack.enter_context(rt.capture_dispatch())
            stack.enter_context(rt.accelerate_gammapy_sensitivity(batch=True))
            stack.enter_context(rt.accelerate_gammapy_covariance(shared_model=True))
            stack.enter_context(
                rt.accelerate_gammapy_fits(
                    flux_points=True, joint=True, batch=True, minuit_batch=True
                )
            )
            stack.enter_context(rt.accelerate_gammapy_regions(maps=True))
            stack.enter_context(rt.accelerate_wcs_copies())
        try:
            mon.register_callback(tool, events.PY_START, begin)
            mon.register_callback(tool, events.PY_RETURN, finish)
            for i, code in enumerate(statements(source)):
                for func in codes:
                    flags = events.PY_RETURN | (events.PY_START if func in methods else 0)
                    mon.set_local_events(tool, func, flags if i in (71, 104) else 0)
                exec(code, env)
                if i in (71, 104):
                    assert held is None
                    print("Observed", i, len(rows), file=sys.stderr, flush=True)
        finally:
            for func in codes:
                mon.set_local_events(tool, func, 0)
            mon.register_callback(tool, events.PY_START, None)
            mon.register_callback(tool, events.PY_RETURN, None)
            mon.free_tool_id(tool)
        assert len(retained) == len(searches) > 0
        for likelihood, ds in retained.values():
            assert likelihood.function.__self__ is ds
            assert likelihood.function.__func__ is original
        report = dict(
            rows=rows,
            searches=searches,
            warnings=seen(log),
            calls={"|".join(k): v for k, v in calls.items()},
        )
        Path("trials.json").write_text(json.dumps(report, sort_keys=True, allow_nan=False))


def compare(folder):
    a, b = [json.loads((folder / arm / "trials.json").read_bytes()) for arm in ("stock", "current")]
    assert not a.pop("calls")
    calls = b.pop("calls")
    assert a["searches"] == b["searches"] and a["warnings"] == b["warnings"]
    for i, (x, y) in enumerate(zip(a["rows"], b["rows"], strict=True)):
        for k in x:
            assert x[k] == y[k], (i, k)
    assert a == b
    rows, searches = a["rows"], a["searches"]
    assert {s[0] for s in searches} == {71, 104}
    assert {s[1] for s in searches} == {"optimize"}
    assert sum(s[3] - s[2] for s in searches) == len(rows)
    assert all(len(r["maps"]) == 4 for r in rows)
    assert 0 < calls["gammapy.Datasets.stat_sum|rust|minuit norm"] <= len(rows)
    print(
        json.dumps(
            dict(
                trials=len(rows),
                observations=4 * len(rows),
                columns={k: digest([row[k] for row in rows]) for k in rows[0]},
                warnings=digest(a["warnings"]),
                searches=searches,
                calls=calls,
                audit_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            ),
            sort_keys=True,
            indent=2,
        )
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if sys.argv[1] == "compare":
        compare(Path(sys.argv[2]))
    else:
        assert sys.argv[1] in ("stock", "current")
        observe(sys.argv[1])
