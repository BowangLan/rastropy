"""Pinned Julian date text comparison and balanced paired schedule."""

import hashlib
import itertools
import json
import random
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, sha

HERE = Path(__file__).resolve().parent
SEED = 3052026
CACHE = "573979ccfd47d451c4e2d722a2e37d422617586b"
COLUMN = "95668c80889135a939a72790443e119a14c736977c304b0f47745478dd1dfb04"
N = 829357
CASES = {
    "medium": 8192,
    "large": 131072,
    "full": N,
    "super": 5 * N,
    "unicode": 131072,
    "file": N,
}
VERSIONS = ["3.12.16", "7.2.4", "2.5.5", "1.18.1", "2.0.1.5"]
STATIC = (
    ".github/workflows/julian-text.yml",
    "docs/benchmarks/development275/schedule.py",
    "examples/julian_dates.py",
    *(
        f"docs/benchmarks/development305/{p}"
        for p in (
            "extract.py",
            "METHOD.md",
            "measure.sh",
            "run.py",
            "study.py",
        )
    ),
)
SOURCE = (
    *STATIC,
    "Cargo.toml",
    "Cargo.lock",
    "build.rs",
    "pyproject.toml",
    "uv.lock",
    *(
        f"src/rastropy/{p}.py"
        for p in (
            "__init__",
            "_config",
            "_compat",
            "time/__init__",
            "time/_scales",
            "time/_julian",
        )
    ),
    *(f"rust/src/{p}.rs" for p in ("lib", "short_stack_mad", "time_scale", "time_scale/julian")),
)


def sources():
    return {p: sha(ROOT / p) for p in SOURCE}


def orders():
    arms = ["stock", "control", "current"]
    rng = random.Random(SEED)
    rounds = [arms]
    for _ in range(2):
        group = list(itertools.permutations(arms))
        rng.shuffle(group)
        rounds.extend(list(p) for p in group)
    return rounds


def encode(d):
    return json.dumps(d, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(d):
    return hashlib.sha256(encode(d)).hexdigest()


CALLS = {"time.input|rust|mjd.text": 1, "time.output|rust|jd.text": 1}
