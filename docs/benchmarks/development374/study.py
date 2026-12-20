"""Opening once versus repeated access, matched worker pairs and balanced crossover design."""

import json
import random
from collections import Counter
from itertools import pairwise, permutations
from pathlib import Path

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development374.tasks import BATCH, CALLS, FILES, HEADERS
from docs.benchmarks.development374.tasks import TASKS as SPEC

HERE = Path(__file__).resolve().parent
SEED = 3742026
MODES = ("stock", "prior", "current", "single", "direct")
ARMS = tuple(f"{mode}{suffix}" for mode in MODES for suffix in ("", "2"))
TASKS = tuple(BATCH)
BLOCKS = 5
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
    "src/rastropy/_fits_open.py",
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
    "examples/fits_open_images.py",
    "examples/fits_image_reads.py",
    "docs/benchmarks/development373/files.json",
    *(
        f"docs/benchmarks/development373/{module}.py"
        for module in ("inputs", "tasks", "oracle", "outcome")
    ),
    "docs/benchmarks/development370/inputs.py",
    "docs/benchmarks/development357/download.py",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development309/run.py",
    *(
        f"docs/benchmarks/development374/{name}"
        for name in (
            "PROOF.md",
            "METHOD.md",
            "study.py",
            "forms.json",
            "oracle.py",
            "tasks.py",
            "outcome.py",
            "reference.json",
            "run.py",
            "measure.sh",
            "field_check.py",
        )
    ),
    ".github/workflows/fits-open.yml",
)


def mode(arm):
    require(arm in ARMS, "worker")
    return arm.removesuffix("2")


def accelerated(arm):
    return mode(arm) in ("prior", "current", "direct")


def separate(arm):
    return mode(arm) in ("single", "direct")


def truth(tier):
    file = HERE / "reference.json"
    require(
        sha(file) == "bc2b2106a4bd38680efe4e89311c8ab49357c6ed873523ada7c32e8c1a1520e4", "reference"
    )
    full = json.loads(file.read_bytes())
    require(tier in TASKS, "operation")
    return dict(inputs=full["inputs"], answer=full["answers"][tier])


def route(arm, tier):
    if not accelerated(arm):
        return {}
    files = FILES[tier] * BATCH[tier]
    headers = files * (2 if tier in HEADERS else 1)
    if mode(arm) == "prior":
        answer = {"fits.header|rust|card images": headers}
        if tier in ("m13", "stack", "jwst_five"):
            answer["fits.scale|rust|pseudo integer"] = files
        return answer
    if mode(arm) == "current":
        if tier in ("m13", "stack"):
            return {"fits.open|astropy|original HDU": files, "fits.open|astropy|end of file": files}
        answer = {"fits.open|rust|primary": files, "fits.open|rust|materialize header": headers}
        # One open walks the intervening extensions, even for a sparse selection.
        if last := max(SPEC[tier].indices):
            answer["fits.open|rust|image"] = last * files
        return answer
    visits = CALLS[tier] * BATCH[tier]
    answer = {}
    if tier in ("m13", "stack", "jwst_five"):
        answer["fits.getdata|astropy|outside local image domain"] = files
        visits -= files
    if visits:
        name = "image and header" if tier in HEADERS else "image"
        answer["fits.getdata|rust|" + name] = visits
    return answer


def validate_block(rows):
    expected = Counter(ARMS)
    require(len(rows) == 10 and all(Counter(row) == expected for row in rows), "complete rounds")
    require(all(Counter(col) == expected for col in zip(*rows, strict=True)), "balanced positions")
    adjacent = Counter(pair for row in rows for pair in pairwise(row))
    require(adjacent == Counter(permutations(ARMS, 2)), "ordered pairs")


def orders(tier):
    rng = random.Random(SEED + TASKS.index(tier))
    result = []
    for _ in range(BLOCKS):
        items = list(ARMS)
        rng.shuffle(items)
        rows = [[items[(i + k) % 10] for k in (0, 1, 9, 2, 8, 3, 7, 4, 6, 5)] for i in range(10)]
        rng.shuffle(rows)
        validate_block(rows)
        result.extend(rows)
    return result
