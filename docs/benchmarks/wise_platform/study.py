"""Follow one WISE exposure selection through three magnitude-to-flux conversions."""

import argparse
import base64
import math
import os
import platform
import sys
import warnings
from pathlib import Path
from tempfile import TemporaryDirectory

import astropy
import numpy as np
from astropy.utils import data

import rastropy as rt
from docs.benchmarks.arm_timeseries.probe import bindings
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.doctor_check import catalog
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.infrared_survey import check, convert, photometry, replay, sensitivity
from examples import infrared_search as app
from rastropy import _native

HERE = Path(__file__).resolve().parent
PLAN = "f0286a4053f4f9715ee147f67443ba5025e58c2fffbe602a7ade0f9d9d7929d2"
MODES = ("native", "default", "restricted")


def identify():
    require(sha(HERE / "METHOD.md") == PLAN, "design")
    (host,) = [
        h
        for h, (_, system, arch, *_) in catalog.HOSTS.items()
        if (platform.system(), platform.machine()) == (system, arch)
    ]
    minor = f"{sys.version_info.major}.{sys.version_info.minor}"
    info, _ = catalog.read(7)[catalog.key(host, minor)]
    require(sha(Path(_native.__file__)) == info["native"], "installed full preview")
    for m in (rt, _native, astropy, np):
        require(
            Path(m.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()),
            "installed modules",
        )
    power = np.lib.introspect.opt_func_info(func_name="^power$", signature="float64")
    return dict(
        python=platform.python_version(),
        host=host,
        machine=platform.machine(),
        kernel=power.get("power", {}).get("ddd"),
        numpy=np.__version__,
        astropy=astropy.__version__,
        disabled=os.environ.get("NPY_DISABLE_CPU_FEATURES"),
        native=info["native"],
        revision=os.environ.get("GITHUB_SHA"),
        run=os.environ.get("GITHUB_RUN_ID"),
    )


def pack(x, flux, selection, visits):
    """Compress just the conversion, retaining repeated values separately if necessary."""
    require(x.shape == flux.shape and x.dtype == flux.dtype == "<f8", "paired binary64")
    require(np.isfinite(x).all() and np.all(np.isfinite(flux) & (flux > 0)), "finite conversion")
    keys, first, inv = np.unique(x.ravel(), return_index=True, return_inverse=True)
    v = flux.ravel()[first]
    unique = np.array_equal(v[inv].reshape(x.shape), flux)
    save = v if unique else flux.ravel()
    return dict(
        keys=digest(keys.astype("<f8")),
        order=digest(x.tobytes()),
        expanded=digest(flux.tobytes()),
        unique=unique,
        flux=base64.b64encode(save.astype("<f8").tobytes()).decode(),
        selection=check.arrays(*selection),
        visits=check.arrays(*visits),
    )


def unpack(x, table):
    if "order" in table:
        require(digest(x.tobytes()) == table["order"], "magnitude order")
    if table.get("unique", True):
        return photometry.expand(table, x)
    require(digest(np.unique(x).astype("<f8")) == table["keys"], "magnitude set")
    buf = base64.b64decode(table["flux"], validate=True)
    values = np.frombuffer(buf, dtype="<f8").reshape(x.shape)
    require(np.all(np.isfinite(values) & (values > 0)), "valid exposure flux")
    require(digest(values) == table["expanded"], "conversion bytes")
    return values


def prepare(v, m, rows, f):
    """Use the original WISE coaddition formula after explicitly supplying both flux vectors."""
    require(
        f.shape == (2, len(m.clean)) and np.all(np.isfinite(f) & (f > 0)), "positive exposure flux"
    )
    p, t = rows["parent"][m.clean], rows["mjd"][m.clean]
    if not len(p):
        require(len(v.counts) == 0, "empty visit sizes")
        return v
    start = np.r_[0, 1 + np.flatnonzero((np.diff(p) != 0) | (np.diff(t) > app.MAX_GAP))]
    count = np.diff(np.r_[start, len(t)])
    groups = np.repeat(np.arange(len(start)), count)
    keep = count >= 3
    require(np.array_equal(count[keep], v.counts), "visit sizes")

    def med(x):
        return app.group_medians(x, groups, start, count)

    flux, errors = [], []
    for y, k in zip(f, ("e1", "e2"), strict=True):
        sigma = y * (0.4 * math.log(10)) * rows[k][m.clean]
        level = med(y)
        spread = med(np.abs(y - level[groups]))
        std = np.sqrt(np.add.reduceat(sigma * sigma, start)) / count
        error = np.maximum(std, 1.4826 * spread / np.sqrt(count))
        flux.append(level[keep])
        errors.append(error[keep])
    return v._replace(flux=np.stack(flux), errors=np.stack(errors))


def compare(v, name, folder, work):
    original = bindings()
    a, choices, _, states = replay.solve(v, folder / (name + ".csv"))
    require(original == bindings(), "unchanged reference")
    with rt.capture_dispatch(details=True) as trace, rt.accelerate_bayesian_blocks():
        accelerated = replay.solve(v, work / (name + ".csv"))
    require(original == bindings(), "restored methods")
    require(trace == {("stats.bayesian_blocks", "rust", "measures"): 1610}, "execution routes")
    require(canonical(a) == canonical(accelerated[0]), "within-host agreement")
    require(
        (folder / (name + ".csv")).read_bytes() == (work / (name + ".csv")).read_bytes(),
        "CSV bytes",
    )
    decisions = sensitivity.normalized(choices, states)
    require(len(decisions) == 823 and a["samples"] == check.arrays(*v), "all choices and inputs")
    return dict(result=a, decisions=digest(canonical(decisions)), native_fits=a["fits"]), (
        choices,
        states,
    )


def explore(folder, work):
    identity = identify()
    _, tables, _ = sensitivity.load()
    path = work / "measurements.fits"
    convert.build(path, *convert.source(photometry.HERE))
    parents, rows = app.read(path)
    v, m = app.prepare(parents, rows)
    require(len(v.parents) == 823 and len(rows) == 317755, "fixed sample")
    x = photometry.magnitudes(rows, m.clean)
    flux = np.stack([10.0 ** (-0.4 * (band - 12.0)) for band in x])
    native = pack(x, flux, m, v)
    require(np.array_equal(flux, unpack(x, native)), "exact conversion")
    require(check.arrays(*prepare(v, m, rows, flux)) == check.arrays(*v), "native coaddition")
    jobs = {}
    values = {}
    for mode in MODES:
        chosen = native if mode == "native" else tables[mode]
        require(chosen["selection"] == check.arrays(*m), "selection")
        prepared = v if mode == "native" else prepare(v, m, rows, unpack(x, chosen))
        jobs[mode], values[mode] = compare(prepared, mode, folder, work)
        print(mode, jobs[mode]["result"]["file"], jobs[mode]["decisions"], flush=True)
    report = {k: sensitivity.compare_draw(values["default"], values[k]) for k in MODES}
    return dict(
        identity=identity,
        inputs=check.input_record(path, parents, rows, v, m),
        table=native,
        observations=jobs,
        comparisons=report,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    output = cli.parse_args().output
    output.mkdir(exist_ok=False)
    data.conf.allow_internet = False
    with warnings.catch_warnings(), TemporaryDirectory() as tmp:
        warnings.simplefilter("error")
        result = explore(output, Path(tmp))
    (output / "comparison.json").write_bytes(canonical(result) + b"\n")
    for file in sorted(output.iterdir()):
        print("WISE_INPUT", output.name + "/" + file.name, sha(file), flush=True)
