"""Factor changes to the reference grid and photometry with stock Astropy only."""

import json
import math
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import astropy
import numpy as np
from astropy.timeseries.periodograms.bls import methods
from numpy.lib.introspect import opt_func_info

from benchmarks.transit_survey import input_state, state
from docs.benchmarks.development275.schedule import host, require, sha
from examples import short_transits as example

HERE = Path(__file__).resolve().parent
CASES = ("default", "limited", "grid", "photometry", "both")


def sample(folder, label):
    curves = example.read_curves(folder / "selected.npz")
    require(len(curves) == 64, "target count")
    bls = example.BoxLeastSquares
    periods, durations = example.grid()
    if label in ("grid", "both"):
        with np.load(folder / "default.npz") as f:
            periods = f["periods"] * periods.unit
    values = dict(periods=periods.value)
    i = 0

    def construct(t, y, dy):
        nonlocal i
        a, b = f"flux{i}", f"error{i}"
        if label in ("photometry", "both"):
            with np.load(folder / "default.npz") as f:
                y, dy = f[a], f[b]
        values[a], values[b] = y.copy(), dy.copy()
        i += 1
        return bls(t, y, dy=dy)

    with (
        patch.object(example, "BoxLeastSquares", construct),
        patch.object(example, "grid", return_value=(periods, durations)),
    ):
        results = example.search(curves)
    require(i == 64 and "rastropy" not in sys.modules, "expected stock calls")
    for j, (_, _, result, mask, _) in enumerate(results):
        values[f"power{j}"] = np.asarray(result.power)
        values[f"mask{j}"] = mask
    np.savez(folder / f"{label}.npz", **values)
    return dict(
        power=opt_func_info(func_name="^power$", signature="float64")["power"]["ddd"],
        disabled=os.getenv("NPY_DISABLE_CPU_FEATURES"),
        input=input_state(curves),
        **state(results),
    )


def compare(folder, rows):
    deltas, switches = {}, []
    with np.load(folder / "default.npz") as a, np.load(folder / "limited.npz") as b:
        for key in a.files:
            if key.startswith(("power", "mask")):
                continue
            require(np.all(a[key] > 0) and np.all(b[key] > 0), "positive inputs")
            diff = a[key].view("i8") - b[key].view("i8")
            if np.any(diff):
                deltas[key] = [[int(j), int(diff[j])] for j in np.flatnonzero(diff)]
        for i, (first, other) in enumerate(
            zip(rows["default"]["peaks"], rows["limited"]["peaks"], strict=True)
        ):
            if first == other:
                continue
            row = dict(source=first[0], index=i)
            for label, f, selected, alt in (
                ("default", a, first, other),
                ("limited", b, other, first),
            ):
                k = selected[1]
                power = f[f"power{i}"]
                top, second = map(float, (power[k], power[alt[1]]))
                row[label] = dict(
                    trial=k,
                    period=float(f["periods"][k]),
                    power=top,
                    other=second,
                    gap_ulps=(top - second) / math.ulp(top),
                    ties=int(np.count_nonzero(power == top)),
                    mask=np.flatnonzero(f[f"mask{i}"]).tolist(),
                )
            switches.append(row)
    return dict(deltas=deltas, switches=switches)


def audit(folder):
    require(sha(folder / "selected.json") == sha(HERE / "targets.json"), "input manifest")
    rows = {}
    for label in CASES:
        env = os.environ.copy()
        env.pop("NPY_DISABLE_CPU_FEATURES", None)
        if label != "default":
            env["NPY_DISABLE_CPU_FEATURES"] = "X86_V4"
        rows[label] = json.loads(
            subprocess.check_output([sys.executable, "-B", __file__, str(folder), label], env=env)
        )
        print(label, rows[label]["sha256"], flush=True)
    return dict(
        host=host(),
        driver=sha(Path(__file__)),
        example=sha(Path(example.__file__)),
        reference=sha(Path(sys.modules[methods.bls_impl.__module__].__file__)),
        versions=[sys.version.split()[0], astropy.__version__, np.__version__],
        rows=rows,
        **compare(folder, rows),
    )


if __name__ == "__main__":
    _, dest, *args = sys.argv
    folder = Path(dest)
    if args:
        print(json.dumps(sample(folder, *args), allow_nan=False))
    else:
        result = audit(folder)
        (folder / "selection.json").write_text(json.dumps(result, allow_nan=False))
