"""Image reads, matched worker pairs and balanced crossover design."""

import json
import random
from collections import Counter
from itertools import pairwise, permutations

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development373.inputs import HERE
from docs.benchmarks.development373.tasks import BATCH, CALLS

SEED = 3732026
MODES = ("stock", "prior", "current")
ARMS = tuple(f"{mode}{suffix}" for mode in MODES for suffix in ("", "2"))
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
    "src/rastropy/_fits_getdata.py",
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
    "examples/fits_image_reads.py",
    "docs/benchmarks/development370/inputs.py",
    "docs/benchmarks/development357/download.py",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development309/run.py",
    *(
        f"docs/benchmarks/development373/{name}"
        for name in (
            "PROOF.md",
            "METHOD.md",
            "study.py",
            "files.json",
            "oracle.py",
            "tasks.py",
            "outcome.py",
            "reference.json",
            "inputs.py",
            "run.py",
            "measure.sh",
            "field_check.py",
        )
    ),
    ".github/workflows/fits-getdata.yml",
)


def mode(arm):
    require(arm in ARMS, "worker")
    return arm.removesuffix("2")


def accelerated(arm):
    return mode(arm) in ("prior", "current")


def truth(tier):
    file = HERE / "reference.json"
    require(
        sha(file) == "95c4f2b5c2586a43aefaefd6c2d6e6f695ec10a6f1850cf869291fd2fb2a7038", "reference"
    )
    full = json.loads(file.read_bytes())
    require(tier in TASKS, "operation")
    return dict(inputs=full["inputs"], answer=full["answers"][tier])


def route(arm, tier):
    if not accelerated(arm):
        return {}
    calls = CALLS[tier] * BATCH[tier]
    if mode(arm) == "prior":
        headers = 2 if tier in ("hst", "jwst", "jwst_headers", "tess_headers") else 1
        routes = {"fits.header|rust|card images": headers * calls}
        if tier in ("m13", "stack"):
            routes["fits.scale|rust|pseudo integer"] = calls
        return routes
    if tier in ("m13", "stack"):
        return {"fits.getdata|astropy|outside local image domain": calls}
    label = "image and header" if tier.endswith("_headers") else "image"
    return {"fits.getdata|rust|" + label: calls}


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
