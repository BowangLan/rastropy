"""Freeze the ordered contrasts, input identities and six-worker crossover."""

import json
import random
from collections import Counter
from itertools import pairwise, permutations

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development379.tasks import CASES, HERE, LITERALS, TASKS

VERSIONS = ["7.2.4", "2.5.5"]
SEED = 3792026
MODES = ("stock", "prior", "current")
ARMS = tuple(f"{a}{suffix}" for a in MODES for suffix in ("", "2"))
BLOCKS = {k: v.blocks for k, v in CASES.items()}
SOURCES = (
    "Cargo.lock",
    "Cargo.toml",
    "build.rs",
    "pyproject.toml",
    "uv.lock",
    "examples/common_calls.py",
    "examples/quantity_scalars.py",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development309/run.py",
    "docs/benchmarks/development357/download.py",
    "docs/benchmarks/development377/tasks.py",
    "docs/benchmarks/development378/bindings.py",
    "docs/benchmarks/development378/tasks.py",
    *(
        f"docs/benchmarks/development379/{part}"
        for part in (
            "METHOD.md",
            "PROOF.md",
            "study.py",
            "tasks.py",
            "outcome.py",
            "observed.py",
            "negative.py",
            "observed.jsonl",
            "run.py",
            "sites.json",
            "survey.py",
            "sources.txt",
            "measure.sh",
        )
    ),
    ".github/workflows/quantity-scalars.yml",
)
PACKAGE = tuple((HERE / "sources.txt").read_text().splitlines())


def mode(arm):
    require(arm in ARMS, "arm")
    return arm.removesuffix("2")


def accelerated(arm):
    return mode(arm) != "stock"


def expected(tier):
    raw = (HERE / "observed.jsonl").read_bytes().splitlines()
    require(len(raw) == len(TASKS), "observed coverage")
    return json.loads(raw[TASKS.index(tier)])[tier]


def route(arm, tier):
    calls = {}
    n = CASES[tier].size
    if accelerated(arm) and tier in ("collect", "packed"):
        calls["Quantity.stack|rust|common unit"] = 1
        calls["Quantity.__new__|rust|collection options"] = 1
    if mode(arm) == "current":
        if tier in LITERALS:
            calls["Quantity.__new__|rust|scalar unit name"] = 18 * (n // 38)
            calls["Quantity.__new__|rust|scalar"] = 13 * (n // 38)
        elif tier == "degrees":
            calls["Quantity.__new__|rust|scalar unit name"] = n
        elif tier not in ("collect", "array", "flags", "column"):
            calls["Quantity.__new__|rust|scalar"] = n
    return calls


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
