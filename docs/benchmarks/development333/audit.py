"""Compare all likelihood evaluations, including previously held map and matrix references."""

import contextlib
import hashlib
import json
import os
import sys
import warnings
from pathlib import Path
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def array(a):
    if a is None:
        return None
    x = np.asarray(a)
    return [type(a).__name__, x.dtype.str, x.shape, x.strides, x.flags.num, x.tobytes().hex()]


def map_state(m):
    if m is None:
        return None
    return [type(m).__name__, str(m.unit), m.geom.axes.names, array(m.data)]


def matrices(data):
    model = data[0]._models[0]
    return [
        vars(obj._covariance).get("_data") if obj._covariance is not None else None
        for obj in (data, model, model.spectral_model)
    ]


def record(data, held, old):
    model = data[0]._models[0]
    group = matrices(data)
    params = [(p.name, p.value.hex(), float(p.error).hex(), p.frozen) for p in model.parameters]
    state = []
    for d in data:
        ev = next(iter(d.evaluators.values()))
        cache = ev._computation_cache
        pred = vars(ev).get("_compute_npred")
        prior = old.get(id(ev), (None, None))
        state.append(
            [
                d.name,
                map_state(pred),
                map_state(cache),
                pred is cache,
                pred is prior[0],
                cache is prior[1],
                array(ev._cached_parameter_values),
                array(ev._cached_parameter_values_previous),
                map_state(d.mask),
            ]
        )
        old[id(ev)] = (pred, cache)
    return dict(
        parameters=params,
        observations=state,
        covariance=[array(a) for a in group],
        held=[array(a) for a in held],
        aliases=[a is b for a in held for b in group],
    )


def run(arm):
    from astropy.utils import data, iers
    from gammapy.modeling.iminuit import MinuitLikelihood

    from docs.benchmarks.development332.worker import check, statements

    data.conf.allow_internet = False
    iers.conf.auto_download = False
    iers.conf.auto_max_age = None
    source = check(Path(os.environ["GAMMAPY_DATA"]))
    env = dict(__name__="__main__", __file__=str(source), __package__=None)
    assert "rastropy" not in sys.modules
    active = arm == "current"
    if active:
        sys.path.insert(0, str(ROOT / "src"))
        import rastropy as rt
        from rastropy import _native

        assert _native.build_info()["profile"] == "release"
    rows = []
    old = {}
    original = MinuitLikelihood.fcn

    def inspect(self, *factors):
        total = original(self, *factors)
        rows.append(dict(factors=array(factors), total=array(total), **record(datasets, held, old)))
        return total

    with contextlib.ExitStack() as stack, warnings.catch_warnings(record=True) as log:
        calls = {}
        if active:
            calls = stack.enter_context(rt.capture_dispatch())
            stack.enter_context(rt.accelerate_gammapy_sensitivity(batch=True))
            stack.enter_context(rt.accelerate_gammapy_covariance(shared_model=True))
            stack.enter_context(rt.accelerate_gammapy_fits(flux_points=True, joint=True))
        items = statements(source)
        for code in items[:63]:
            exec(code, env)
        datasets = env["datasets"]
        held = matrices(datasets)
        before = [array(a) for a in held]
        with patch.object(MinuitLikelihood, "fcn", inspect):
            exec(items[63], env)
        result = env["result_joint"]
        final = dict(
            success=result.success,
            nfev=result.nfev,
            stat=array(result.total_stat),
            covariance_result=array(result.covariance_result.matrix),
            **record(datasets, held, old),
        )
        effects = [(w.category.__name__, str(w.message)) for w in log]
    info = dict(
        rows=rows,
        final=final,
        before=before,
        warnings=effects,
        calls={"|".join(k): n for k, n in calls.items()},
    )
    Path("trials.json").write_text(json.dumps(info, sort_keys=True, allow_nan=False))


def compare(folder):
    a, b = [json.loads((folder / arm / "trials.json").read_bytes()) for arm in ("stock", "current")]
    assert not a.pop("calls")
    calls = b.pop("calls")
    for i, (x, y) in enumerate(zip(a["rows"], b["rows"], strict=True)):
        for key in x:
            assert x[key] == y[key], (i, key)
    assert a == b and a["final"]["success"]
    rows = a["rows"]
    assert len(rows) == a["final"]["nfev"] and len(rows) > 0
    assert all(len(x["observations"]) == 4 for x in rows)
    assert calls["gammapy.WStatFitStatistic.stat_sum_dataset|rust|joint spectrum"] > 0
    print(
        json.dumps(
            dict(
                trials=len(rows),
                observations=len(rows) * 4,
                columns={k: digest([r[k] for r in rows]) for k in rows[0]},
                outside={k: digest(v) for k, v in a.items() if k != "rows"},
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
        run(sys.argv[1])
