"""Frozen JWST operations, matched worker pairs and balanced crossover design."""

import json
import random
from collections import Counter
from itertools import pairwise, permutations

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development369.inputs import HERE

SEED = 3692026
MODES = ("stock", "once", "current", "fixed")
ARMS = tuple(f"{mode}{suffix}" for mode in MODES for suffix in ("", "2"))
BATCH = {"detector": 8, "select": 2, "groups": 1}
TASKS = tuple(BATCH)
BLOCKS = 6
VERSIONS = ["7.2.4", "2.5.5"]
SOURCES = (
    "Cargo.toml",
    "Cargo.lock",
    "pyproject.toml",
    "uv.lock",
    "build.rs",
    "rust/src/lib.rs",
    "rust/src/fits_getval.rs",
    "src/rastropy/__init__.py",
    "src/rastropy/_compat.py",
    "src/rastropy/_config.py",
    "src/rastropy/_fits_getval.py",
    "examples/jwst_exposure_groups.py",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development309/run.py",
    *(
        f"docs/benchmarks/development369/{name}"
        for name in (
            "PROOF.md",
            "METHOD.md",
            "study.py",
            "input.json",
            "reference.json",
            "inputs.py",
            "run.py",
            "measure.sh",
            "field_check.py",
        )
    ),
    ".github/workflows/jwst-keywords.yml",
)


def mode(arm):
    require(arm in ARMS, "worker")
    return arm.removesuffix("2")


def accelerated(arm):
    return mode(arm) in ("current", "fixed")


def truth(tier):
    file = HERE / "reference.json"
    require(
        sha(file) == "4dd67d9605e57c9e0139d0536d643870b3b0b22995dcc65db9522d9ca00e43f4", "reference"
    )
    full = json.loads(file.read_bytes())
    require(tier in TASKS, "operation")
    return dict(inputs=full["inputs"], answer=full[tier])


def route(arm, tier):
    if not accelerated(arm):
        return {}
    text, card, missing = {"detector": (15, 0, 0), "select": (75, 0, 3), "groups": (1230, 30, 45)}[
        tier
    ]
    return {
        f"fits.getval|rust|{label}": n * BATCH[tier]
        for label, n in (("text", text), ("card", card), ("missing", missing))
        if n
    }


def validate_block(rows):
    expected = Counter(ARMS)
    require(len(rows) == 8 and all(Counter(row) == expected for row in rows), "complete rounds")
    require(all(Counter(col) == expected for col in zip(*rows, strict=True)), "balanced positions")
    adjacent = Counter(pair for row in rows for pair in pairwise(row))
    require(adjacent == Counter(permutations(ARMS, 2)), "ordered pairs")


def orders(tier):
    rng = random.Random(SEED + TASKS.index(tier))
    result = []
    for _ in range(BLOCKS):
        items = list(ARMS)
        rng.shuffle(items)
        rows = [[items[(i + k) % 8] for k in (0, 1, 7, 2, 6, 3, 5, 4)] for i in range(8)]
        rng.shuffle(rows)
        validate_block(rows)
        result.extend(rows)
    return result
