"""Freeze the four implementations, dispatch counts and paired crossover schedule."""

import json
import random
from collections import Counter
from itertools import pairwise, permutations

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development376.tasks import (
    BATCH,
    CALLS,
    FILES,
    HERE,
    PRIVATE,
    TASKS,
)

SEED = 3762026
MODES = ("stock", "prior", "plain", "current")
ARMS = tuple(f"{mode}{suffix}" for mode in MODES for suffix in ("", "2"))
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
    "rust/src/fits_getheader.rs",
    "rust/src/fits_getheader/info.rs",
    "rust/src/fits_image.rs",
    "src/rastropy/__init__.py",
    "src/rastropy/_compat.py",
    "src/rastropy/_config.py",
    *(
        f"src/rastropy/_fits_{k}.py"
        for k in (
            "getval",
            "getheader",
            "info",
            "getdata",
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
    "examples/unsigned_fits.py",
    "examples/fits_image_reads.py",
    "examples/fits_open_images.py",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development296/frames.json",
    "docs/benchmarks/development296/detectors.py",
    "docs/benchmarks/development309/run.py",
    "docs/benchmarks/development357/download.py",
    "docs/benchmarks/development370/inputs.py",
    "docs/benchmarks/development373/files.json",
    *(f"docs/benchmarks/development373/{k}.py" for k in ("inputs", "tasks", "oracle", "outcome")),
    *(
        f"docs/benchmarks/development374/{k}.py"
        for k in ("tasks", "oracle", "outcome", "run", "study")
    ),
    "docs/benchmarks/development375/tasks.py",
    *(
        f"docs/benchmarks/development376/{name}"
        for name in (
            "PROOF.md",
            "METHOD.md",
            "study.py",
            "oracle.py",
            "tasks.py",
            "outcome.py",
            "reference.json",
            "run.py",
            "measure.sh",
            "field_check.py",
        )
    ),
    ".github/workflows/fits-unsigned.yml",
)


def mode(arm):
    require(arm in ARMS, "worker")
    return arm.removesuffix("2")


def accelerated(arm):
    return mode(arm) != "stock"


def truth(tier):
    file = HERE / "reference.json"
    require(
        sha(file) == "d9be3cc0f82ea7058e6eaba9d9865f2cc36c1b5487fcbfb944977c7d2fc55549", "reference"
    )
    doc = json.loads(file.read_bytes())
    spec = TASKS[tier]
    return dict(inputs={k: doc["inputs"][k] for k in spec.paths}, answer=doc["answers"][tier])


def route(arm, tier):
    if not accelerated(arm):
        return {}
    files = FILES[tier] * BATCH[tier]
    calls = CALLS[tier] * BATCH[tier]
    if mode(arm) == "prior":
        reason = "private read" if tier in PRIVATE else "pseudo integer"
        return {
            "fits.header|rust|card images": calls * (2 if tier == "jwst_headers" else 1),
            f"fits.scale|rust|{reason}": files,
        }
    reason = "unsigned private read" if tier in PRIVATE else "unsigned copy"
    label = "rust|" + reason if mode(arm) == "current" else "astropy|outside local image domain"
    result = {"fits.getdata|" + label: files}
    if calls > files:
        result["fits.getdata|rust|image"] = calls - files
    return result


def validate_block(rows):
    expected = Counter(ARMS)
    require(len(rows) == len(ARMS) and all(Counter(r) == expected for r in rows), "rounds")
    require(all(Counter(col) == expected for col in zip(*rows, strict=True)), "positions")
    adjacent = Counter(pair for row in rows for pair in pairwise(row))
    require(adjacent == Counter(permutations(ARMS, 2)), "ordered pairs")


def orders(tier):
    rng = random.Random(SEED + list(TASKS).index(tier))
    result = []
    for _ in range(BLOCKS):
        items = list(ARMS)
        rng.shuffle(items)
        rows = [[items[(i + k) % 8] for k in (0, 1, 7, 2, 6, 3, 5, 4)] for i in range(8)]
        rng.shuffle(rows)
        validate_block(rows)
        result.extend(rows)
    return result
