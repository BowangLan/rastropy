"""Fixed sizes, three computation paths and two column choices on one core."""

import json
import random
from pathlib import Path

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development362.stage import SIZES

HERE = Path(__file__).resolve().parent
TASKS = tuple(SIZES)
BLOCKS = dict(medium=5, large=4, super=3)
KEEP = dict(medium=2210, large=17231, super=264833)
LAYOUTS = ("wide", "projected")
FIELDS = dict(wide=129, projected=19)
ROW_BYTES = dict(wide=504, projected=80)
ARMS = ("stock", "repeat", "current")
PATHS = tuple(f"{k}-{a}" for k in LAYOUTS for a in ARMS)
CLOCKS = ("stack", "job")
SOURCES = (
    "Cargo.lock",
    "Cargo.toml",
    "build.rs",
    "pyproject.toml",
    "uv.lock",
    "rust/src/lib.rs",
    "rust/src/hstack.rs",
    "src/rastropy/__init__.py",
    "src/rastropy/_compat.py",
    "src/rastropy/_config.py",
    "src/rastropy/table/__init__.py",
    "src/rastropy/table/operations.py",
    "src/rastropy/table/_horizontal.py",
    "src/rastropy/table/grouped.py",
    "examples/legacy_photoz.py",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development309/run.py",
    "docs/benchmarks/development362/PROOF.md",
    "docs/benchmarks/development362/METHOD.md",
    "docs/benchmarks/development362/reference.jsonl",
    "docs/benchmarks/development362/reference.py",
    "docs/benchmarks/development362/stage.py",
    "docs/benchmarks/development362/study.py",
    "docs/benchmarks/development362/measure.sh",
    "docs/benchmarks/development362/run.py",
    ".github/workflows/legacy-photoz.yml",
)


def truth(tier):
    docs = [json.loads(row) for row in (HERE / "reference.jsonl").read_bytes().splitlines()]
    require([list(row) for row in docs] == [[k] for k in TASKS], "tiers")
    ref = next(row[tier] for row in docs if tier in row)
    require(ref["selected"] == KEEP[tier] and ref["rows"] == SIZES[tier], "reference")
    return ref


def orders(blocks):
    rng = random.Random(3622026)
    arms = list(PATHS)
    result = []
    for _ in range(blocks):
        rng.shuffle(arms)
        # Every position and every directed pair of distinct neighbors
        # appears once per six-round block.
        rows = [[arms[(j + i) % 6] for i in (0, 1, 5, 2, 4, 3)] for j in range(6)]
        rng.shuffle(rows)
        result.extend(rows)
    return result


def route(label):
    return {"table.hstack|rust|equal rows": 1} if label.endswith("-current") else {}
