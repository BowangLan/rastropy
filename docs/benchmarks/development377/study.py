"""Freeze the ordered contrasts, input identities and six-worker crossover."""

import json
import random
from collections import Counter
from itertools import pairwise, permutations

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development377.oracle import truth
from docs.benchmarks.development377.tasks import CATALOGS, HERE

VERSIONS = ["7.2.4", "2.5.5"]
SEED = 3772026
MODES = ("stock", "prior", "current")
ARMS = tuple(f"{a}{suffix}" for a in MODES for suffix in ("", "2"))
CLOCKS = ("read", "map")
TASKS = tuple(CATALOGS)
BLOCKS = dict(zip(TASKS, (8, 8, 8, 5, 4, 4, 3, 3), strict=True))
SOURCES = (
    "Cargo.lock",
    "Cargo.toml",
    "build.rs",
    "pyproject.toml",
    "uv.lock",
    "rust/src/lib.rs",
    "rust/src/fits_masks.rs",
    "rust/src/fits_pack.rs",
    "rust/src/fits_valid.rs",
    "src/rastropy/__init__.py",
    "src/rastropy/_config.py",
    "src/rastropy/_compat.py",
    *("src/rastropy/_fits_" + name + ".py" for name in ("getval", "valid", "masks", "pack")),
    "examples/catalog_counts.py",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development309/run.py",
    "docs/benchmarks/development357/download.py",
    "docs/benchmarks/development367/prefix.py",
    *(
        f"docs/benchmarks/development377/{part}"
        for part in (
            "METHOD.md",
            "PROOF.md",
            "study.py",
            "tasks.py",
            "outcome.py",
            "oracle.py",
            "observed.py",
            "negative.py",
            "reference.jsonl",
            "observed.jsonl",
            "run.py",
            "field_check.py",
            "measure.sh",
        )
    ),
    ".github/workflows/fits-table-masks.yml",
)


def mode(arm):
    require(arm in ARMS, "arm")
    return arm.removesuffix("2")


def accelerated(arm):
    return mode(arm) != "stock"


def expected(tier):
    row = tuple(CATALOGS).index(tier)
    outcome = json.loads((HERE / "observed.jsonl").read_bytes().splitlines()[row])[tier]
    ref = truth(tier)
    require(outcome["reference"] == digest(canonical(ref)), "independent reference")
    return outcome


def route(arm, tier):
    if mode(arm) == "current" and tier != "fibers":
        return {"fits.table_read|rust|numeric masks": 1}
    if mode(arm) == "prior" and tier in ("standard", "medium"):
        return {"fits.table_read|rust|complete": 1}
    return {}


def validate_block(rows):
    expected = Counter(ARMS)
    require(len(rows) == len(ARMS) and all(Counter(r) == expected for r in rows), "workers")
    require(all(Counter(col) == expected for col in zip(*rows, strict=True)), "positions")
    adjacent = Counter(pair for row in rows for pair in pairwise(row))
    require(adjacent == Counter(permutations(ARMS, 2)), "ordered pairs")


def orders(tier):
    rng = random.Random(SEED + TASKS.index(tier))
    result = []
    for _ in range(BLOCKS[tier]):
        labels = list(ARMS)
        rng.shuffle(labels)
        rows = [[labels[(i + k) % 6] for k in (0, 1, 5, 2, 4, 3)] for i in range(6)]
        rng.shuffle(rows)
        validate_block(rows)
        result.extend(rows)
    return result
