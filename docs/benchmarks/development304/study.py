"""Fixed WCS experiment definitions and provenance."""

import hashlib
import itertools
import json
import random
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.development275.schedule import orders as balanced

HERE = Path(__file__).resolve().parent
SEED = 3042026
# (files, construction count per pass, passes in each clock)
CASES = {
    "kepler": (17, 17, 6),
    "tiles": (8, 8, 8),
    "tess": (10, 20, 1),
    "raw": (10, 20, 1),
    "export": (10, 20, 1),
    "mosaic": (8, 80, 1),
}
TASKS = tuple(CASES)
VERSIONS = ["3.12.16", "7.2.4", "2.5.5", "1.18.1"]
STATIC = (
    "docs/benchmarks/development215/notebook/data.json",
    "docs/benchmarks/development272/kepler_inputs.py",
    "docs/benchmarks/development302/inputs.sha256",
    "docs/benchmarks/development269/inputs.json",
    "docs/benchmarks/development269/consumer/pyproject.toml",
    "docs/benchmarks/development269/consumer/uv.lock",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development285/run.py",
    "docs/benchmarks/development286/run.py",
    "docs/benchmarks/development290/run.py",
    "docs/benchmarks/development290/super.json",
    "docs/benchmarks/development291/observe.py",
    "benchmarks/m17.py",
    "examples/tess_footprints.py",
    ".github/workflows/wcs-header.yml",
    *(
        f"docs/benchmarks/development304/{s}"
        for s in ("measure.sh", "study.py", "run.py", "mosaic.py", "METHOD.md", "keywords.py")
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
            "_compat",
            "_config",
            "_frame_copy",
            "wcs/__init__",
            "wcs/_header",
            "wcs/_grid",
            "wcs/_mapping",
            "wcs/_reuse",
            "wcs/_sample",
        )
    ),
    *(f"rust/src/{p}.rs" for p in ("lib", "wcs_header", "wcs_sample", "short_stack_mad")),
)


def sources():
    return {p: sha(ROOT / p) for p in SOURCE}


def inputs(task):
    if task == "kepler":
        raw = json.loads((HERE.parent / "development215/notebook/data.json").read_bytes())
        return {n: h for n, h in sorted(raw.items()) if n.endswith(".fits")}
    if task in ("tiles", "mosaic"):
        raw = json.loads((HERE.parent / "development269/inputs.json").read_bytes())
        return {
            n: h["sha256"]
            for n, h in sorted(raw.items())
            if task == "mosaic" or n.endswith(".fits.gz")
        }
    lines = (HERE.parent / "development302/inputs.sha256").read_text().splitlines()
    return {n: h for h, n in (line.split() for line in lines)}


def orders(task):
    arms = ["stock", "control", "current"]
    if task == "mosaic":
        arms.insert(2, "previous")
        return [arms, *balanced(arms, 3)]
    rng = random.Random(SEED)
    rounds = [arms]
    for _ in range(2):
        group = list(itertools.permutations(arms))
        rng.shuffle(group)
        rounds.extend(list(p) for p in group)
    return rounds


def calls(task):
    _, n, passes = CASES[task]
    route = "image" if task in ("kepler", "tiles", "mosaic") else "SIP"
    return {"wcs.init|rust|" + route: n * passes}


def encode(d):
    return json.dumps(d, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(d):
    return hashlib.sha256(encode(d)).hexdigest()


def check_map(route, cpus):
    require(
        route
        == dict(
            evictions=0,
            fallbacks=0,
            hits=16,
            max_partitions=len(cpus),
            misses=8,
            parallel=8,
            peak_bytes=134826336,
            projected=8,
            restored=True,
            retained_bytes=0,
            sample_fallbacks=0,
            sampled=24,
            stores=8,
        ),
        "mosaic mapping or sampling",
    )
