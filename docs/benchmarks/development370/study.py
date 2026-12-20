"""Frozen FITS operations, matched worker pairs and balanced crossover design."""

import json
import random
from collections import Counter
from itertools import pairwise, permutations

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development370.inputs import HERE

SEED = 3702026
MODES = ("stock", "once", "prior", "current")
ARMS = tuple(f"{mode}{suffix}" for mode in MODES for suffix in ("", "2"))
BATCH = {"jwst": 1, "hst": 1, "legacy": 3, "sdss": 3, "cos": 1, "schema": 1}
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
    "rust/src/fits_getheader.rs",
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
    "examples/fits_exposure_inventory.py",
    "docs/benchmarks/development357/download.py",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development309/run.py",
    *(
        f"docs/benchmarks/development370/{name}"
        for name in (
            "PROOF.md",
            "METHOD.md",
            "study.py",
            "inputs.json",
            "observations.py",
            "outcome.py",
            "reference.json",
            "inputs.py",
            "run.py",
            "measure.sh",
            "field_check.py",
        )
    ),
    ".github/workflows/fits-headers.yml",
)


def mode(arm):
    require(arm in ARMS, "worker")
    return arm.removesuffix("2")


def accelerated(arm):
    return mode(arm) in ("prior", "current")


def truth(tier):
    file = HERE / "reference.json"
    require(
        sha(file) == "5f56cb8ccb0ea66223d5be0ce95dbb77544219fb23234a8b9cae84f1cd01f22d", "reference"
    )
    full = json.loads(file.read_bytes())
    require(tier in TASKS, "operation")
    return dict(inputs=full["inputs"], answer=full["answer"][tier])


def route(arm, tier):
    if not accelerated(arm):
        return {}
    if mode(arm) == "prior":
        calls = dict(jwst=45, hst=24, legacy=6, sdss=6, cos=44, schema=8)
        return {"fits.header|rust|card images": calls[tier] * BATCH[tier]}
    primary, image, binary = dict(
        jwst=(15, 15, 0),
        hst=(8, 0, 8),
        legacy=(2, 0, 2),
        sdss=(2, 0, 2),
        cos=(24, 0, 8),
        schema=(0, 0, 4),
    )[tier]
    return {
        f"fits.getheader|rust|{label}": n * BATCH[tier]
        for label, n in (("primary", primary), ("image", image), ("binary table", binary))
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
