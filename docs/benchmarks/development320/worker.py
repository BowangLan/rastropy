"""One unmodified tutorial in a new interpreter and empty working directory."""

import ast
import contextlib
import io
import json
import os
import resource
import sys
import time
import warnings
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRIOR = HERE.parent / "development292"
sys.path.insert(0, str(PRIOR))

from capture import Capture  # noqa: E402
from products import products, sha  # noqa: E402


def digest(x):
    return sha(json.dumps(x, sort_keys=True, allow_nan=False).encode())


def check(folder):
    files = json.loads((PRIOR / "inputs.json").read_bytes())
    assert len(files) == 7
    for name, (_, expected) in files.items():
        assert sha((folder / name).read_bytes()) == expected, name
    return folder / "spectral_analysis.py"


def statements(source):
    text = source.read_text()
    lines = text.splitlines(keepends=True)
    code = []
    for node in ast.parse(text).body:
        part = "\n" * (node.lineno - 1) + "".join(lines[node.lineno - 1 : node.end_lineno])
        code.append(compile(part, str(source), "exec", dont_inherit=True))
    assert len(code) == 107
    return code


def seen(items):
    return [
        (
            w.category.__module__,
            w.category.__qualname__,
            str(w.message),
            Path(w.filename).name,
            w.lineno,
        )
        for w in items
    ]


def run(role, site):
    from astropy.utils import data, iers

    data.conf.allow_internet = False
    iers.conf.auto_download = False
    iers.conf.auto_max_age = None
    import astropy
    import gammapy
    import matplotlib.pyplot as plt
    import numpy as np
    from astropy import units as u
    from astropy.coordinates import SkyCoord
    from astropy.table import Table
    from astropy.time import Time
    from gammapy.datasets import Datasets
    from gammapy.estimators.parameter import ParameterSensitivityEstimator as Est
    from gammapy.modeling import Fit
    from gammapy.modeling.covariance import Covariance
    from gammapy.modeling.selection.nested import NestedModelSelection as Test
    from gammapy.stats.fit_statistics import WStatFitStatistic
    from pydantic import BaseModel

    assert role in ("stock", "control", "previous", "current")
    assert (astropy.__version__, gammapy.__version__, np.__version__) == ("7.2.4", "2.2", "2.5.5")
    assert plt.get_backend().lower() == "agg"
    assert len(os.sched_getaffinity(0)) == 1 and os.environ["PYTHONHASHSEED"] == "0"
    folder = Path(os.environ["GAMMAPY_DATA"])
    source = check(folder)
    items = statements(source)
    prepared = {}
    for code in items[1:16]:
        exec(code, prepared)
    active = role in ("previous", "current")
    bindings = (
        Est.parameter_matching_significance,
        Test.ts_asimov,
        Covariance.get_subcovariance,
        Covariance.set_subcovariance,
        Fit.optimize,
        Fit.confidence,
        Fit.stat_profile,
        vars(WStatFitStatistic)["stat_sum_dataset"],
        Datasets.models,
    )
    assert "rastropy" not in sys.modules
    native = None
    if active:
        sys.path.insert(0, str(site))
        import rastropy as r
        import rastropy._gammapy_covariance
        import rastropy._gammapy_fits
        import rastropy._gammapy_sensitivity

        assert Path(r.__file__).resolve().is_relative_to(site)
        native = sha(Path(r._native.__file__).read_bytes())
    roots = json.loads((PRIOR / "checkpoints.json").read_bytes())
    capture = Capture(Path.cwd(), np, u, Table, Time, SkyCoord, BaseModel)
    env = {"__name__": "__main__", "__file__": str(source), "__package__": None}
    snapshots = {}
    times = []

    def stamp():
        return time.perf_counter_ns(), time.process_time_ns()

    def elapsed(then):
        return [a - b for a, b in zip(stamp(), then, strict=True)]

    with (
        warnings.catch_warnings(record=True) as log,
        r.capture_dispatch() if active else contextlib.nullcontext() as audit,
    ):
        start = stamp()
        with (
            r.accelerate_gammapy_sensitivity() if active else contextlib.nullcontext(),
            r.accelerate_gammapy_covariance(shared_model=role == "current")
            if active
            else contextlib.nullcontext(),
            r.accelerate_gammapy_fits() if active else contextlib.nullcontext(),
        ):
            times.append(elapsed(start))
            for i, code in enumerate(items):
                start = stamp()
                exec(code, env)
                times.append(elapsed(start))
                if str(i) in roots:
                    snap = capture.snapshot(env, i, roots[str(i)], final=i == 106)
                    snapshots[str(i)] = digest(
                        [snap["selected"], snap["selected_object_identity_aliases"]]
                    )
            start = stamp()
        times.append(elapsed(start))
        plots = []
        for f in plt.get_fignums():
            output = io.BytesIO()
            plt.figure(f).savefig(output, format="png", dpi=100)
            plots.append(sha(output.getvalue()))
    assert bindings == (
        Est.parameter_matching_significance,
        Test.ts_asimov,
        Covariance.get_subcovariance,
        Covariance.set_subcovariance,
        Fit.optimize,
        Fit.confidence,
        Fit.stat_profile,
        vars(WStatFitStatistic)["stat_sum_dataset"],
        Datasets.models,
    )
    assert active == ("rastropy" in sys.modules)
    assert len(snapshots) == 19 and len(plots) == 8
    assert env["obs_ids"] == [23523, 23526, 23559, 23592]
    assert env["result_joint"].success and env["result_stacked"].success
    fits = [float(env[k].total_stat) for k in ("result_joint", "result_stacked")]
    files = {str(p): p.read_bytes() for p in Path("spectrum_analysis").iterdir()}
    cleaned, _ = products(files)
    check(folder)
    results = dict(
        fits=fits,
        plots=plots,
        snapshots=snapshots,
        warnings=seen(log),
        products={k: sha(repr(v).encode()) for k, v in cleaned.items()},
    )
    assert len(times) == 109
    return dict(
        role=role,
        native=native,
        times=times,
        observed=results,
        raw_files={k: sha(v) for k, v in files.items()},
        calls={"|".join(k): n for k, n in (audit or {}).items()},
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    report = run(sys.argv[1], Path(sys.argv[2]).resolve())
    Path("result.json").write_text(json.dumps(report, sort_keys=True, allow_nan=False) + "\n")
