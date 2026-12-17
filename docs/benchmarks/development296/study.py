"""Frozen tasks, source stamps, call counts and exact acceptance rules."""

import json
from pathlib import Path

from docs.benchmarks.development266.report import FIELDS, GUIDE_DIGEST
from docs.benchmarks.development275.schedule import ROOT, orders, require, sha

HERE = Path(__file__).resolve().parent
CASES = ("guide", "medium", "large", "super", "overscan", "bitmap")
ARMS = ("stock", "control", "previous", "current")
FRAMES = json.loads((HERE / "frames.json").read_bytes())
RAW = "ccd.043.0.fits"
STATIC = (
    "benchmarks/photutils_aperture.py",
    "docs/benchmarks/development266/consumer/pyproject.toml",
    "docs/benchmarks/development266/consumer/uv.lock",
    "docs/benchmarks/development266/report.py",
    "docs/benchmarks/development275/schedule.py",
    "examples/ccd_previews.py",
    *(
        f"docs/benchmarks/development296/{name}"
        for name in ("METHOD.md", "study.py", "run.py", "frames.json", "detectors.py", "measure.sh")
    ),
)
SOURCES = (
    *STATIC,
    "Cargo.toml",
    "Cargo.lock",
    "pyproject.toml",
    "rust/src/lib.rs",
    "rust/src/image_limits.rs",
    "rust/src/gaussian.rs",
    "rust/src/fits_image.rs",
    *(
        "src/rastropy/" + f
        for f in ("__init__.py", "_config.py", "_image_limits.py", "_gaussian.py", "_fits_image.py")
    ),
)


def manifest():
    return {p: sha(ROOT / p) for p in SOURCES}


def inputs(task):
    require(task in CASES, "task")
    if task == "guide":
        return {"aperture.rst": GUIDE_DIGEST}
    if task in ("bitmap", "medium"):
        return {RAW: FRAMES[RAW]}
    if task in ("overscan", "large"):
        return {k: v for k, v in FRAMES.items() if "/" not in k and int(k.split(".")[1]) >= 14}
    return FRAMES.copy()


def order(task):
    return orders(ARMS, 5 if task == "guide" else 3)


def calls(task, arm):
    hits = {}
    n = len(inputs(task))
    if arm in ("previous", "current"):
        if task == "guide":
            hits["photutils.datasets.make_model_image:rust:ordered Gaussian stamps"] = 2
        else:
            hits["fits.header:rust:card images"] = n
            hits[
                "fits.scale:rust:" + ("pseudo integer" if task == "bitmap" else "private read")
            ] = n
    if arm == "current":
        hits["visualization.AsymmetricPercentileInterval.get_limits:rust:"] = n
    return hits


def check(task, arm, row, reference, audit):
    require(row["arm"] == arm and row["task"] == task and row["audit"] is audit, "visit")
    require(row["calls"] == (calls(task, arm) if audit else {}), "dispatch " + str(row["calls"]))
    require(
        row["output"] == reference and row["warnings"] == [] and row["restored"] is True, "parity"
    )
    require(all(type(row[k]) is int and row[k] > 0 for k in ("wall", "cpu", "rss")), "counters")
    if task == "guide":
        require(set(reference) == FIELDS, "guide observations")
    else:
        require(reference["png"] and reference["pixels"] and reference["dimensions"], "output")
    if task in ("guide", "bitmap"):
        require(row["inner"] is None, "no inner phase")
    else:
        require(
            type(row["inner"]) is int
            and 0 < row["inner"] < row["wall"]
            and len(reference["cuts"]) == len(inputs(task)),
            "limit clock",
        )
