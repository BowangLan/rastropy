"""Frozen protocol and source inventory for the Gaussian integration study."""

import hashlib
import itertools
import json
import random
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, require, sha

HERE = Path(__file__).resolve().parent
SIZES = {"medium": 4, "large": 16, "super": 64}
CASES = (*SIZES, "field", "spectrum")
ARMS = ("stock", "control", "current")
CHEAPER = ("center", "oversample")
MODES = ("integrate", *CHEAPER)
SEED = 3012026
M67 = "b213e11a44a23d09ff48a42165479d21ef63620531c917020b8ff6afb0997418"
SDSS = "6956775a6d003ffe13c9dd75d5e961209720b4ca7af057b8c9fb4a391337212c"
VERSIONS = ["3.12.16", "7.2.4", "2.5.5", "1.18.1", "3.1.1"]
STATIC = (
    "examples/m67_artificial_stars.py",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development266/consumer/pyproject.toml",
    "docs/benchmarks/development266/consumer/uv.lock",
    *(
        f"docs/benchmarks/development301/{p}"
        for p in ("METHOD.md", "study.py", "run.py", "measure.sh")
    ),
    ".github/workflows/gaussian-integration.yml",
)
SOURCES = (
    *STATIC,
    "Cargo.toml",
    "Cargo.lock",
    "build.rs",
    "pyproject.toml",
    "uv.lock",
    *(f"rust/src/{p}.rs" for p in ("quadrature", "lib", "short_stack_mad", "flat_distance")),
    *(f"src/rastropy/{p}.py" for p in ("__init__", "_quadrature", "_config", "_table_scope")),
)


def manifest():
    return {p: sha(ROOT / p) for p in SOURCES}


def input_file(task):
    require(task in CASES, "unknown dataset")
    return ("spectrum.fits", SDSS) if task == "spectrum" else ("M6707HH.fits", M67)


def orders():
    rng = random.Random(SEED)
    schedule = [list(ARMS) + list(CHEAPER) + ["center_scope", "oversample_scope"]]
    for _ in range(2):
        perms = list(itertools.permutations(ARMS))
        rng.shuffle(perms)
        for group in perms:
            # Separate alternatives from the three same-method timings.
            alt = list(CHEAPER)
            rng.shuffle(alt)
            schedule.append([*group, *alt])
    return schedule


def method(arm):
    return "integrate" if arm in ARMS else arm.removesuffix("_scope")


def scope(arm):
    return arm == "current" or arm.endswith("_scope")


def hits(task, index, arm):
    if index or arm != "current":
        return {}
    dim = 1 if task == "spectrum" else 2
    return {f"convolution.discretize_integrate_{dim}D|rust|first panel": SIZES.get(task, 1)}


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(obj):
    return hashlib.sha256(encode(obj)).hexdigest()
