"""Diagnose stock output variation upstream of BoxLeastSquares.power."""

import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import astropy
import numpy as np
from astropy import timeseries
from astropy.timeseries.periodograms.bls import methods
from numpy.lib.introspect import opt_func_info

from benchmarks import transit_survey as survey
from docs.benchmarks.development275.schedule import host, require, sha
from examples.short_transits import read_curves

BLS = timeseries.BoxLeastSquares
KERNEL = methods.bls_impl


def sample(folder, label):
    curves = read_curves(folder / "stars.npz")
    freeze = np.load(folder / "default.npz") if label == "replay" else None
    arrays = {}

    def construct(t, y, dy):
        k = len(arrays["flux"])
        if freeze is not None:
            y, dy = freeze[f"flux{k}"], freeze[f"error{k}"]
        arrays["flux"].append(y.copy())
        arrays["error"].append(dy.copy())
        return BLS(t, y, dy=dy)

    def kernel(*args):
        for key, a in zip(("time", "centered", "weight", "period", "duration"), args[:5]):
            arrays[key].append(a.copy())
        return KERNEL(*args)

    for name in ("flux", "error", "time", "centered", "weight", "period", "duration"):
        arrays[name] = []
    with (
        patch.object(timeseries, "BoxLeastSquares", construct),
        patch.object(methods, "bls_impl", kernel),
    ):
        results = survey.search(curves)
    require(len(results) == len(arrays["time"]) == len(curves) == 32, "missing observations")
    for _, _, result, mask, model in results:
        for key, value in dict(**result, mask=mask, model=model).items():
            if key != "objective":
                arrays.setdefault("out_" + key, []).append(np.asarray(value))
    np.savez(
        folder / f"{label}.npz",
        **{f"{name}{i}": arr for name, rows in arrays.items() for i, arr in enumerate(rows)},
    )
    require("rastropy" not in sys.modules, "contaminated control")
    return dict(
        power=opt_func_info(func_name="^power$", signature="float64")["power"]["ddd"],
        disabled=os.getenv("NPY_DISABLE_CPU_FEATURES"),
        observations={
            tier: dict(input=survey.input_state(curves[:n]), **survey.state(results[:n]))
            for tier, n in survey.TIERS.items()
        },
    )


def compare(folder, name):
    totals = {}
    with np.load(folder / "default.npz") as a, np.load(folder / f"{name}.npz") as b:
        require(a.files == b.files, "missing field")
        for key in a.files:
            left, right = a[key], b[key]
            require(left.dtype == right.dtype and left.shape == right.shape, "schema")
            row = totals.setdefault(key.rstrip("0123456789"), [0, 0, 0])
            row[0] += left.size
            if left.tobytes() != right.tobytes():
                row[1] += int(
                    (
                        np.any(
                            left.view("u1").reshape(-1, left.itemsize)
                            != right.view("u1").reshape(-1, right.itemsize),
                            axis=1,
                        )
                    ).sum()
                )
                row[2] = max(row[2], float(np.max(np.abs(left.astype(float) - right))))
    return totals


def diagnose(folder, catalog):
    survey.prepare(catalog, folder)
    observations = {}
    for label in ("default", "limited", "replay"):
        env = os.environ.copy()
        env.pop("NPY_DISABLE_CPU_FEATURES", None)
        if label != "default":
            env["NPY_DISABLE_CPU_FEATURES"] = "X86_V4"
        observations[label] = json.loads(
            subprocess.check_output([sys.executable, "-B", __file__, str(folder), label], env=env)
        )
    return dict(
        host=host(),
        driver=sha(Path(__file__)),
        reference=sha(Path(sys.modules[KERNEL.__module__].__file__)),
        versions=[sys.version.split()[0], astropy.__version__, np.__version__],
        survey=sha(Path(survey.__file__)),
        rows=observations,
        differences={key: compare(folder, key) for key in ("limited", "replay")},
    )


if __name__ == "__main__":
    _, root, arg = sys.argv
    if arg in ("default", "limited", "replay"):
        print(json.dumps(sample(Path(root), arg), allow_nan=False))
    else:
        record = diagnose(Path(root), Path(arg))
        (Path(root) / "stock_probe.json").write_text(json.dumps(record, allow_nan=False))
