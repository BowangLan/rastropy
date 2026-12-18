"""Fit one shared source normalization with 4, 32 and 256 ON/OFF spectra."""

import contextlib
import gc
import hashlib
import json
import os
import platform
import resource
import subprocess
import sys
import time
import warnings
from pathlib import Path

import astropy
import gammapy
import iminuit
import numpy as np
import scipy
from astropy.utils import data, iers
from gammapy.datasets import Datasets
from gammapy.modeling import Fit
from gammapy.modeling.models import PowerLawSpectralModel, ScaleSpectralModel, SkyModel
from run import HERE, ROOT, matched, sources

from docs.benchmarks.development320.worker import check, statements

SIZES = (4, 32, 256)
ORDERS = ("ABCD", *matched.ORDERS)
INDEX = np.linspace(0.45, 1.85, 25)
FAST = "gammapy.WStatFitStatistic.stat_sum_dataset|rust|profile"
HIT = "gammapy.Datasets.stat_sum|rust|minuit norm"


def load():
    data.conf.allow_internet = False
    iers.conf.auto_download = False
    iers.conf.auto_max_age = None
    folder = Path(os.environ["GAMMAPY_DATA"])
    matched.download(folder)
    source = check(folder)
    env = dict(__name__="__main__", __file__=str(source), __package__=None)
    for code in statements(source)[:63]:
        exec(code, env)
    ds = env["datasets"]
    assert tuple(map(int, ds.names)) == (23523, 23526, 23559, 23592)
    return ds


def build(template, n):
    rows = [template[i % 4].copy(name=f"run{i}") for i in range(n)]
    ds = Datasets(rows)
    spec = ScaleSpectralModel(
        PowerLawSpectralModel(index=2.6, amplitude="3.45e-11 cm-2 s-1 TeV-1", reference="1 TeV")
    )
    ds.models = [SkyModel(spectral_model=spec, name="crab")]
    spec.norm.scan_values = INDEX.copy()
    return ds, spec.norm


def observe(ds, p, result, log, fit):
    assert result.success and not p.frozen and np.isfinite(result.total_stat)
    assert result.nfev > 0 and result.nfev == fit._minuit.nfcn
    assert result.minuit is fit._minuit
    assert fit._minuit.fcn._fcn.__self__.function == ds.stat_sum
    assert p.value == result.models[0].spectral_model.norm.value
    assert np.array_equal(p.scan_values, INDEX)
    h = hashlib.sha256()

    def add(value):
        x = np.asarray(value)
        h.update(str((x.dtype.str, x.shape, x.strides)).encode())
        h.update(x.tobytes())

    for value in (
        p.value,
        p.factor,
        p.error,
        result.total_stat,
        fit._minuit.fval,
        fit._minuit.values,
        fit._minuit.errors,
        fit._minuit.covariance,
    ):
        add(value)
    for d in ds:
        ev = next(iter(d.evaluators.values()))
        assert ev.edisp.pdf_matrix.shape == (67, 27)
        for x in (
            d.counts.data,
            d.counts_off.data,
            d.mask.data,
            ev._cached_parameter_values,
            ev._cached_parameter_values_previous,
            ev._compute_npred.data,
            ev._computation_cache.data,
        ):
            add(x)
    for owner in (ds, ds[0]._models[0], ds[0]._models[0].spectral_model):
        if owner._covariance is not None:
            add(owner._covariance.data)
    return dict(
        digest=h.hexdigest(),
        warnings=[(w.category.__name__, str(w.message)) for w in log],
        stat=float(result.total_stat).hex(),
        value=float(p.value).hex(),
        nfev=int(result.nfev),
        message=result.message,
    )


def visit(rt, template, n, arm):
    ds, p = build(template, n)
    fit = Fit()
    active = arm in "CD"
    gc.collect()
    with warnings.catch_warnings(record=True) as log, rt.capture_dispatch() as calls:
        warnings.simplefilter("always")
        start = time.perf_counter_ns(), time.process_time_ns()
        with (
            rt.accelerate_gammapy_covariance(shared_model=True)
            if active
            else contextlib.nullcontext(),
            rt.accelerate_gammapy_fits(minuit_batch=arm == "D")
            if active
            else contextlib.nullcontext(),
        ):
            result = fit.optimize(datasets=ds)
        clocks = [time.perf_counter_ns() - start[0], time.process_time_ns() - start[1]]
    observed = observe(ds, p, result, log, fit)
    routes = {"|".join(key): val for key, val in calls.items()}
    if active:
        assert routes[FAST] > 0
        assert (
            routes[FAST] + routes["gammapy.WStatFitStatistic.stat_sum_dataset|gammapy|reference"]
            == (result.nfev + 1) * n
        ), routes
        hits = routes.get(HIT, 0)
        assert (0 < hits < result.nfev) if arm == "D" else hits == 0
    else:
        assert not routes
    return dict(arm=arm, ns=clocks, observed=observed, calls=routes)


def main(out, n):
    assert len(os.sched_getaffinity(0)) == 1 and n in SIZES
    folder = out / "scans"
    folder.mkdir()
    os.chdir(folder)
    template = load()
    site = out / "site"
    sys.path.insert(0, str(site))
    import rastropy as rt
    from rastropy import _native

    assert Path(rt.__file__).is_relative_to(site)
    assert _native.build_info()["profile"] == "release"
    packets = []
    for i, order in enumerate(ORDERS):
        records = [visit(rt, template, n, arm) for arm in order]
        if not i:
            ref = records[0]["observed"]
        assert all(r["observed"] == ref for r in records)
        packets.append(records)
        print("round", i, [round(r["ns"][0] / 1e9, 3) for r in records], flush=True)
    info = dict(
        n=n,
        versions=[m.__version__ for m in (gammapy, astropy, np, scipy, iminuit)],
        affinity=sorted(os.sched_getaffinity(0)),
        cpu=next(
            line.split(":", 1)[1].strip()
            for line in Path("/proc/cpuinfo").read_text().splitlines()
            if line.startswith("model name")
        ),
        python=platform.python_version(),
        native=matched.sha(Path(_native.__file__)),
        revision=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        job=os.environ.get("GITHUB_RUN_ID"),
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        sources=sources()
        | {
            str(f.relative_to(ROOT)): matched.sha(f)
            for f in (
                HERE / "SCALING.md",
                HERE / "scaling.py",
                HERE / "scaling.sh",
                ROOT / ".github/workflows/crab-minuit-size.yml",
            )
        },
    )
    (out / "measurements.json").write_text(
        json.dumps(dict(info=info, rounds=packets), sort_keys=True, allow_nan=False) + "\n"
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    main(Path(sys.argv[1]).resolve(), int(sys.argv[2]))
