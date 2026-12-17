"""Fixed study design and artifacts shared by timing and verification."""

import hashlib
import itertools
import json
import random
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, require, sha

HERE = Path(__file__).resolve().parent
SEED = 3032026
# Kepler-69 chronological quarters, finite timestamps and expected event counts.
CASES = {
    "medium": (5, 18758, 661),
    "large": (17, 66388, 2088),
    "super": (0, 1 << 24, 1024),
    "windows": (17, 66388, 465),
    "export": (17, 66388, 2088),
}
TASKS = tuple(CASES)
VERSIONS = ["3.12.16", "7.2.4", "2.5.5", "1.18.1"]
STATIC = (
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development272/kepler_inputs.py",
    "docs/benchmarks/development215/notebook/data.json",
    "examples/kepler_time_lookup.py",
    ".github/workflows/time-index.yml",
    *(
        f"docs/benchmarks/development303/{p}"
        for p in ("METHOD.md", "study.py", "run.py", "measure.sh")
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
            "table/__init__",
            "table/_lookup",
            "table/_time_lookup",
        )
    ),
    *(f"rust/src/{p}.rs" for p in ("lib", "index_lookup", "short_stack_mad")),
)


def sources():
    return {p: sha(ROOT / p) for p in SOURCE}


def inputs(task):
    raw = json.loads((HERE.parent / "development215/notebook/data.json").read_bytes())
    files = sorted((n, h) for n, h in raw.items() if n.endswith(".fits"))
    require(len(files) == 17, "expected 17 quarters")
    return dict(files[: CASES[task][0]])


def orders(task):
    rng = random.Random(SEED)
    arms = ["stock", "control", "current"]
    blocks = []
    if task == "export":
        arms.append("direct")
        perm = arms.copy()
        for _ in range(3):
            rng.shuffle(perm)
            group = [[perm[(i + j) % 4] for j in (0, 1, 3, 2)] for i in range(4)]
            rng.shuffle(group)
            blocks.extend(group)
    else:
        for _ in range(2):
            group = list(itertools.permutations(arms))
            rng.shuffle(group)
            blocks.extend(list(p) for p in group)
    return [arms, *blocks]


def expected(task):
    if task == "windows":
        return {"table.time_lookup|rust|window": CASES[task][2]}
    return {"table.time_lookup|rust|points": 1}


def encode(d):
    return json.dumps(d, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(d):
    return hashlib.sha256(encode(d)).hexdigest()
