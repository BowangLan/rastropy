"""Paired workers, balanced positions and fixed workloads for the ZScale study."""

import json
import random
from collections import Counter
from itertools import pairwise, permutations

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development375.tasks import BATCH, HERE, SHEETS, TASKS

SEED = 3752026
VERSIONS = ["7.2.4", "2.5.5", "13.0.0"]
SOURCES = (
    "Cargo.toml",
    "Cargo.lock",
    "pyproject.toml",
    "uv.lock",
    "build.rs",
    "rust/src/lib.rs",
    "rust/src/zscale.rs",
    "rust/src/short_stack_mad.rs",
    "rust/src/image_limits.rs",
    "rust/src/fits_image.rs",
    "src/rastropy/__init__.py",
    "src/rastropy/_compat.py",
    "src/rastropy/_config.py",
    "src/rastropy/_image_limits.py",
    "src/rastropy/_zscale.py",
    *(
        f"src/rastropy/_fits_{k}.py"
        for k in (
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
    "examples/zscale_sheet.py",
    "docs/benchmarks/development296/frames.json",
    "docs/benchmarks/development296/detectors.py",
    "docs/benchmarks/development373/files.json",
    *(f"docs/benchmarks/development373/{n}.py" for n in ("inputs", "tasks", "oracle")),
    "docs/benchmarks/development370/inputs.py",
    "docs/benchmarks/development357/download.py",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development309/run.py",
    *(
        f"docs/benchmarks/development375/{n}"
        for n in (
            "PROOF.md",
            "METHOD.md",
            "study.py",
            "forms.py",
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
    ".github/workflows/zscale.yml",
)


def modes(tier):
    require(tier in TASKS, "tier")
    base = ("stock", "manual", "current")
    return base + (("prior", "combo") if tier in SHEETS else ())


def arms(tier):
    return tuple(k + suffix for k in modes(tier) for suffix in ("", "2"))


def mode(arm):
    return arm.removesuffix("2")


def accelerated(arm):
    return mode(arm) in ("prior", "current", "combo")


def scales(arm):
    return mode(arm) in ("current", "combo")


def reads(arm):
    return mode(arm) in ("prior", "combo")


def truth(tier):
    file = HERE / "reference.json"
    require(
        sha(file) == "23b9ee3e246c275be919a39fa57971345b918f362234668606eba58714c809ad", "reference"
    )
    doc = json.loads(file.read_bytes())
    spec = TASKS[tier]
    return dict(
        inputs={k: doc["inputs"][k] for k in spec.paths},
        pixels=doc["samples"][SHEETS.get(tier, tier)],
    )


def route(arm, tier):
    require(arm in arms(tier), "arm")
    spec = TASKS[tier]
    answer = {}
    if reads(arm):
        count = len(spec.paths) * BATCH[tier]
        answer["fits.header|rust|card images"] = count
        if tier != "sheet_tess":
            answer["fits.scale|rust|private read"] = count
    if scales(arm):
        answer["visualization.ZScaleInterval.get_limits|rust|sample"] = spec.fits * BATCH[tier]
    return answer


def validate_block(tier, rows):
    workers = arms(tier)
    expected = Counter(workers)
    require(len(rows) == len(workers) and all(Counter(r) == expected for r in rows), "rounds")
    require(all(Counter(col) == expected for col in zip(*rows, strict=True)), "positions")
    adjacent = Counter(pair for row in rows for pair in pairwise(row))
    require(adjacent == Counter(permutations(workers, 2)), "ordered pairs")


def orders(tier):
    rng = random.Random(SEED + list(TASKS).index(tier))
    result = []
    for _ in range(4 if tier in SHEETS else 8):
        items = list(arms(tier))
        rng.shuffle(items)
        n = len(items)
        offsets = [(-1 if j % 2 == 0 else 1) * ((j + 1) // 2) for j in range(n)]
        rows = [[items[(i + k) % n] for k in offsets] for i in range(n)]
        rng.shuffle(rows)
        validate_block(tier, rows)
        result.extend(rows)
    return result
