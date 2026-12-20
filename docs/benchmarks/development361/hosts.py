"""Repeat only stock Astropy with two NumPy CPU settings on the same data."""

import json
import os
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import host, require, sha
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development361.reference import reference, values
from docs.benchmarks.development361.study import FILE, SHA, TASKS
from examples.ztf_angle_lists import SIZES, cone_search, positions, read_columns


def components(sky):
    # Replay Astropy 7.2.4 angular_separation with identical inputs,
    # retaining each intermediate only long enough to hash it.
    from astropy import units as u
    from astropy.coordinates import Angle, SkyCoord

    center = SkyCoord(17.0, -28.0, unit="deg", frame="icrs")
    a, b, c, d = sky.frame._prepare_unit_sphere_coords(center, "warn")
    x = c - a
    s, t = np.sin(x), np.cos(x)
    p, q = np.sin(b), np.cos(b)
    r, h = np.sin(d), np.cos(d)
    y = np.hypot(h * s, q * r - p * h * t)
    z = p * r + q * h * t
    ang = np.arctan2(y, z)
    val = Angle(ang, unit=u.deg).value
    require(values(val) == values(sky.separation(center)), "angular calculation")
    return {
        key: values(v)
        for key, v in (
            ("longitude_delta", x),
            ("latitude", b),
            ("sin_dlon", s),
            ("cos_dlon", t),
            ("sin_lat", p),
            ("cos_lat", q),
            ("numerator", y),
            ("denominator", z),
            ("arctan2", ang),
            ("degrees", val),
        )
    }


def snapshot(path, dest):
    info = np.lib.introspect.opt_func_info(func_name="^(sin|cos|arctan2)$", signature="float64")
    result = dict(
        disabled=os.environ.get("NPY_DISABLE_CPU_FEATURES", ""),
        versions={k: version(k) for k in ("numpy", "astropy", "pyarrow")},
        dispatch={k: next(iter(v.values()))["current"] for k, v in info.items()},
        cases={},
    )
    for task in TASKS:
        truth, margin, ref = reference(path, task)
        fits = dest / (task + ".fits")
        output = cone_search(path, fits, SIZES[task], array=True)
        ids = [values(output[name]) for name in ("objectid", "ra", "dec")]
        require(ids == truth["output"], "membership")
        v = output["radius"].value
        error = float(np.max(np.abs(v - ref)))
        require(error < 1e-11 and margin > 1e-10, "reference bound")
        np.save(dest / (task + ".npy"), v, allow_pickle=False)
        _, a, b = read_columns(path, SIZES[task], array=True)
        result["cases"][task] = dict(
            file=sha(fits),
            input=truth["input"],
            output=ids,
            count=len(v),
            error=error,
            radius=values(v),
            stages=components(positions(a, b)),
        )
    require("rastropy" not in sys.modules, "stock only")
    return result


def compare(out):
    require(sha(out / FILE) == SHA, "archive")
    env = os.environ.copy()
    env.pop("NPY_DISABLE_CPU_FEATURES", None)
    answers = {}
    for name in ("default", "reduced"):
        if name == "reduced":
            env["NPY_DISABLE_CPU_FEATURES"] = "X86_V4"
        dest = out / name
        dest.mkdir()
        raw = subprocess.check_output(
            [sys.executable, "-Bs", __file__, "--child", str(out / FILE), str(dest)], env=env
        )
        answers[name] = json.loads(raw)
    stats = {}
    for task in TASKS:
        pair = []
        for name, obs in answers.items():
            v = np.load(out / name / (task + ".npy"), allow_pickle=False)
            require(values(v) == obs["cases"][task]["radius"], "stored values")
            pair.append(v)
        a, b = pair
        changed = a.view("u8") != b.view("u8")
        stats[task] = dict(
            changed=int(changed.sum()),
            mask=digest(changed),
            max_difference=float(np.max(np.abs(a - b))),
        )
    return dict(
        host=host(),
        job=os.environ.get("GITHUB_RUN_ID"),
        script=sha(Path(__file__)),
        data=SHA,
        stats=stats,
        runs=answers,
    )


if __name__ == "__main__":
    result = (
        snapshot(Path(sys.argv[2]), Path(sys.argv[3]))
        if sys.argv[1] == "--child"
        else compare(Path(sys.argv[1]))
    )
    print(canonical(result).decode())
