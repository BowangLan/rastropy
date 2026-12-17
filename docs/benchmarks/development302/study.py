"""Experimental design shared by the measurement and the archive checker."""

import hashlib
import itertools
import json
import random
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, require, sha

HERE = Path(__file__).resolve().parent
SIZES = {"medium": 1024, "large": 16384, "super": 54268}
PIPELINES = {"exposure": 1, "series": 10}
CUTOUTS = {"astropy": 8192, "photutils": 8192}
TASKS = (*SIZES, *PIPELINES, *CUTOUTS)
SEED = 3022026
ARMS = ("stock", "control", "current")
VERSIONS = ["3.12.16", "7.2.4", "2.5.5", "1.18.1", "3.1.1"]
STATIC = (
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development266/consumer/uv.lock",
    "docs/benchmarks/development266/consumer/pyproject.toml",
    "examples/tess_centroids.py",
    ".github/workflows/tess-centroids.yml",
    *(
        f"docs/benchmarks/development302/{p}"
        for p in (
            "METHOD.md",
            "inputs.sha256",
            "study.py",
            "run.py",
            "independent.py",
            "measure.sh",
        )
    ),
)
SOURCE = (
    *STATIC,
    "Cargo.toml",
    "Cargo.lock",
    "build.rs",
    "uv.lock",
    "pyproject.toml",
    *(
        f"src/rastropy/{p}.py"
        for p in (
            "__init__",
            "_config",
            "_compat",
            "nddata/__init__",
            "nddata/utils",
            "nddata/_centroid",
        )
    ),
    *(f"rust/src/{p}.rs" for p in ("lib", "cutouts", "short_stack_mad")),
)


def sources():
    return {p: sha(ROOT / p) for p in SOURCE}


def inputs(task):
    require(task in TASKS, "task")
    lines = (HERE / "inputs.sha256").read_text().splitlines()
    return {name: h for h, name in (s.split() for s in lines[: PIPELINES.get(task, 1)])}


def orders(task):
    plans = []
    rng = random.Random(SEED)
    for _ in range(2):
        block = list(itertools.permutations(ARMS))
        rng.shuffle(block)
        plans.extend(list(p) for p in block)
    if task in SIZES:
        for r in plans:
            r.append("array")
    return [["stock", "control", "current"] + (["array"] if task in SIZES else []), *plans]


def expected(task):
    if task in CUTOUTS:
        return {"nddata.overlap_slices|rust|intervals": 2 * CUTOUTS[task]}
    return {"photutils.centroid_sources|rust|center of mass": PIPELINES.get(task, 1)}


def encode(d):
    return json.dumps(d, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(d):
    return hashlib.sha256(encode(d)).hexdigest()
