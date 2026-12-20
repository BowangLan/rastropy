"""Separate NumPy's magnitude conversion from the subsequent Bayesian Blocks fits.

This is an untimed diagnostic. Never substitute fluxes during measurement.
"""

import argparse
import base64
import json
import math
import os
import platform
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from astropy.utils import data

from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.infrared_survey import check, convert
from docs.benchmarks.infrared_survey.archive import HERE
from examples import infrared_search as app

DISABLED = "X86_V4,AVX512_ICL,AVX512_SPR"
OBSERVED = "a7cd76bf8ad8bc23e42d0ef69a7bb04b997e0fda9984f0e5bf1ea98715673406"


def magnitudes(x, ids):
    return np.stack((x["w1"][ids], x["w2"][ids]))


def expand(table, values):
    """Decode only the recorded photometric conversion for these input magnitudes."""
    keys, inverse = np.unique(values.ravel(), return_inverse=True)
    require(digest(keys.astype("<f8").tobytes()) == table["keys"], "magnitude set")
    a = np.frombuffer(base64.b64decode(table["flux"], validate=True), dtype="<f8")
    require(len(a) == len(keys) and np.all(np.isfinite(a) & (a > 0)), "flux vector")
    y = a[inverse].reshape(values.shape)
    require(digest(y.tobytes()) == table["expanded"], "exposure fluxes")
    return y


def collect(path):
    """Evaluate the original power expression with its original array lengths."""
    parents, rows = app.read(path)
    visits, m = app.prepare(parents, rows)
    x = magnitudes(rows, m.clean)
    f = np.stack([10.0 ** (-0.4 * (band - 12.0)) for band in x])
    keys, first = np.unique(x.ravel(), return_index=True)
    record = dict(
        numpy=np.__version__,
        power=np.lib.introspect.opt_func_info(func_name="^power$", signature="float64")["power"][
            "ddd"
        ],
        keys=digest(keys.astype("<f8").tobytes()),
        expanded=digest(f.tobytes()),
        flux=base64.b64encode(f.ravel()[first].astype("<f8").tobytes()).decode(),
        visits=check.arrays(*visits),
        selection=check.arrays(*m),
    )
    require(np.array_equal(expand(record, x), f), "one output per input magnitude")
    return record


def reconstruct(v, m, rows, table):
    """Use the unchanged groups and reproduce both coadds from a saved power vector."""
    require(check.arrays(*m) == table["selection"], "selection drift")
    p = rows["parent"][m.clean]
    t = rows["mjd"][m.clean]
    starts = np.r_[0, 1 + np.flatnonzero((np.diff(p) != 0) | (np.diff(t) > 60))]
    sizes = np.diff(np.r_[starts, len(p)])
    groups = np.repeat(np.arange(len(starts)), sizes)
    keep = sizes >= 3
    require(np.array_equal(v.counts, sizes[keep]), "visit size")
    f = expand(table, magnitudes(rows, m.clean))

    def med(a):
        return app.group_medians(a, groups, starts, sizes)

    def band(y, errors):
        s = y * (0.4 * math.log(10)) * errors
        center = med(y)
        scatter = med(np.abs(y - center[groups]))
        formal = np.sqrt(np.add.reduceat(s * s, starts)) / sizes
        scale = np.maximum(formal, 1.4826 * scatter / np.sqrt(sizes))
        return center[keep], scale[keep]

    w1, e1 = band(f[0], rows["e1"][m.clean])
    w2, e2 = band(f[1], rows["e2"][m.clean])
    output = v._replace(flux=np.stack((w1, w2)), errors=np.stack((e1, e2)))
    require(check.arrays(*output) == table["visits"], "coadded visit drift")
    return output


def counts(a, b):
    require(a.shape == b.shape and np.all((a > 0) & (b > 0)), "positive arrays")
    return dict(
        n=a.size,
        changed=int(np.count_nonzero(a != b)),
        max_ulp=int(np.max(np.abs(a.view("<i8") - b.view("<i8")))),
        max_relative=float(np.max(np.abs(a - b) / a)),
    )


def audit(report, path):
    parents, rows = app.read(path)
    v, m = app.prepare(parents, rows)
    x = magnitudes(rows, m.clean)
    first, second = (report[variant] for variant in ("default", "restricted"))
    for r in first, second:
        require(r["numpy"] == np.__version__ == "2.5.5", "NumPy")
    old = reconstruct(v, m, rows, first)
    new = reconstruct(v, m, rows, second)
    require(report["file"] == sha(path), "FITS")
    return dict(
        exposure_flux=counts(expand(first, x), expand(second, x)),
        visit_flux=counts(old.flux, new.flux),
        visit_error=counts(old.errors, new.errors),
    )


def probe(folder):
    path = folder / "measurements.fits"
    convert.build(path, *convert.source(HERE))
    record = dict(
        file=sha(path),
        script=sha(Path(__file__)),
        machine=platform.platform(),
        python=platform.python_version(),
        runner=os.environ.get("GITHUB_RUN_ID"),
        revision=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        disabled=DISABLED,
    )
    for k in ("default", "restricted"):
        env = dict(os.environ)
        env.pop("NPY_DISABLE_CPU_FEATURES", None)
        if k == "restricted":
            env["NPY_DISABLE_CPU_FEATURES"] = DISABLED
        cmd = [sys.executable, "-BPs", str(Path(__file__).resolve()), "--collect", str(path)]
        raw = subprocess.check_output(cmd, env=env, cwd=folder)
        record[k] = json.loads(raw)
        require(raw == canonical(record[k]) + b"\n", "child")
    record["effects"] = audit(record, path)
    return record


def measured_table(report, doc):
    """Only a table reproducing the measured volume and hashes is admissible for replay."""
    require(doc["inputs"]["file"] == report["file"], "measurement file")
    for key in ("default", "restricted"):
        entry = report[key]
        if entry["visits"] == doc["inputs"]["visits"]:
            return entry
    raise ValueError("no matching measured visit arrays")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--collect", type=Path)
    group.add_argument("--output", type=Path)
    a = cli.parse_args()
    data.conf.allow_internet = False
    require("rastropy" not in sys.modules, "reference only")
    if a.collect:
        print(canonical(collect(a.collect)).decode())
    else:
        with TemporaryDirectory() as tmp:
            observed = probe(Path(tmp))
        with a.output.open("xb") as out:
            out.write(canonical(observed) + b"\n")
        print(
            "Selected kernels", [observed[k]["power"]["current"] for k in ("default", "restricted")]
        )
        print(observed["effects"])
        print("Table SHA-256", sha(a.output))
        require("rastropy" not in sys.modules, "Rastropy imported")
