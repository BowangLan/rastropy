"""FITS summary calls, matched worker pairs and balanced crossover design."""

import json
import random
from collections import Counter
from itertools import pairwise, permutations

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development372.inputs import COUNTS, HDUS, HERE, names, text

SEED = 3722026
MODES = ("stock", "prior", "current")
ARMS = tuple(f"{mode}{suffix}" for mode in MODES for suffix in ("", "2"))
GROUPS = {f"{op}_{k}": k for op in ("display", "rows") for k in COUNTS}
GROUPS["save"] = "all"
BATCH = {task: 3 if group in ("legacy", "sdss") else 1 for task, group in GROUPS.items()}
TASKS = tuple(BATCH)
BLOCKS = 8
VERSIONS = ["7.2.4", "2.5.5"]
SOURCES = (
    "Cargo.toml",
    "Cargo.lock",
    "pyproject.toml",
    "uv.lock",
    "build.rs",
    "rust/src/lib.rs",
    "rust/src/fits_getval.rs",
    "rust/src/fits_getheader.rs",
    "rust/src/fits_getheader/info.rs",
    "src/rastropy/_fits_info.py",
    "rust/src/fits_image.rs",
    "src/rastropy/__init__.py",
    "src/rastropy/_compat.py",
    "src/rastropy/_config.py",
    "src/rastropy/_fits_getval.py",
    *(
        f"src/rastropy/_fits_{k}.py"
        for k in (
            "getheader",
            "image",
            "pack",
            "bits",
            "columns",
            "text",
            "valid",
            "fields",
            "detach",
            "header_copy",
            "header_edits",
        )
    ),
    "examples/fits_file_inventory.py",
    "docs/benchmarks/development272/kepler_inputs.py",
    "docs/benchmarks/development370/inputs.py",
    "docs/benchmarks/development370/inputs.json",
    "docs/benchmarks/development357/download.py",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development309/run.py",
    *(
        f"docs/benchmarks/development372/{name}"
        for name in (
            "PROOF.md",
            "METHOD.md",
            "study.py",
            "extra.json",
            "outcome.py",
            "reference.json",
            "inputs.py",
            "run.py",
            "measure.sh",
            "field_check.py",
        )
    ),
    ".github/workflows/fits-info.yml",
)


def mode(arm):
    require(arm in ARMS, "worker")
    return arm.removesuffix("2")


def accelerated(arm):
    return mode(arm) in ("prior", "current")


def truth(tier):
    file = HERE / "reference.json"
    require(
        sha(file) == "63641a4a8ab85870ebe70e1a575ae659627f836856bf61bd541eafb6a8794557", "reference"
    )
    full = json.loads(file.read_bytes())
    require(tier in TASKS, "operation")
    selected = {n: full["rows"][n] for n in names(GROUPS[tier])}
    answer = list(selected.values()) if tier.startswith("rows_") else text(selected)
    return dict(inputs=full["inputs"], answer=answer)


def route(arm, tier):
    if not accelerated(arm):
        return {}
    key = GROUPS[tier]
    if mode(arm) == "prior":
        hdus = sum(HDUS.values()) if key == "all" else HDUS[key]
        return {"fits.header|rust|card images": hdus * BATCH[tier]}
    n = sum(COUNTS.values()) if key == "all" else COUNTS[key]
    return {"fits.info|rust|HDU summaries": n * BATCH[tier]}


def validate_block(rows):
    expected = Counter(ARMS)
    require(len(rows) == 6 and all(Counter(row) == expected for row in rows), "complete rounds")
    require(all(Counter(col) == expected for col in zip(*rows, strict=True)), "balanced positions")
    adjacent = Counter(pair for row in rows for pair in pairwise(row))
    require(adjacent == Counter(permutations(ARMS, 2)), "ordered pairs")


def orders(tier):
    rng = random.Random(SEED + TASKS.index(tier))
    result = []
    for _ in range(BLOCKS):
        items = list(ARMS)
        rng.shuffle(items)
        rows = [[items[(i + k) % 6] for k in (0, 1, 5, 2, 4, 3)] for i in range(6)]
        rng.shuffle(rows)
        validate_block(rows)
        result.extend(rows)
    return result
