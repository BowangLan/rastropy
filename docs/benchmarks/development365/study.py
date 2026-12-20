"""Fixed work sizes, timing schedule and expected execution paths."""

import json
import random
from itertools import permutations
from pathlib import Path

from docs.benchmarks.development275.schedule import require
from examples.gaia_motion import BLOCK, chunks

HERE = Path(__file__).resolve().parent
SEED = 3652026
ARMS = ("stock", "repeat", "current")
SIZES = dict(standard=16384, medium=131072, large=613898, super=6306468)
BLOCKS = dict(standard=6, medium=5, large=3, super=2)
TASKS = tuple(SIZES)
CLOCKS = ("job", "helper", "motion", "basis")
LABEL = "coordinates.UnitSphericalRepresentation.represent_as|rust|"
VERSIONS = ["7.2.4", "2.5.5", "2.0.1.5", "2.0.1", "2.6.0"]
SOURCES = (
    "Cargo.lock",
    "Cargo.toml",
    "build.rs",
    "pyproject.toml",
    "uv.lock",
    "rust/src/lib.rs",
    "rust/src/geometry.rs",
    "rust/src/space_motion.rs",
    "rust/src/short_stack_mad.rs",
    "src/rastropy/__init__.py",
    "src/rastropy/_geometry.py",
    "src/rastropy/_config.py",
    "src/rastropy/_compat.py",
    "src/rastropy/_unit_system.py",
    "src/rastropy/_quantity_scope.py",
    "src/rastropy/_coordinate_text.py",
    "src/rastropy/coordinates/__init__.py",
    "src/rastropy/coordinates/_space_motion.py",
    "examples/gaia_motion.py",
    "docs/benchmarks/development215/notebook/pyproject.toml",
    "docs/benchmarks/development215/notebook/uv.lock",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development309/run.py",
    "docs/benchmarks/development363/stage.py",
    "docs/benchmarks/development363/run.py",
    "docs/benchmarks/development365/PROOF.md",
    "docs/benchmarks/development365/METHOD.md",
    "docs/benchmarks/development365/input.jsonl",
    "docs/benchmarks/development365/reference.jsonl",
    "docs/benchmarks/development365/gaia.py",
    "docs/benchmarks/development365/study.py",
    "docs/benchmarks/development365/stage.py",
    "docs/benchmarks/development365/reference.py",
    "docs/benchmarks/development365/outcomes.py",
    "docs/benchmarks/development365/run.py",
    "docs/benchmarks/development365/measure.sh",
    ".github/workflows/gaia-motion.yml",
)


def orders(tier):
    rng = random.Random(SEED + TASKS.index(tier))
    result = []
    for _ in range(BLOCKS[tier]):
        group = [list(p) for p in permutations(ARMS)]
        rng.shuffle(group)
        result.extend(group)
    return result


def route(tier, arm):
    if arm != "current":
        return {}
    n = len(list(chunks(SIZES[tier])))
    return {
        phase: {LABEL + "position and rates": n, **({LABEL + "position": k * n} if k else {})}
        for phase, k in (("job", 3), ("motion", 2), ("basis", 0))
    }


def truth(tier):
    doc = json.loads((HERE / "reference.jsonl").read_bytes().splitlines()[TASKS.index(tier)])[tier]
    require(BLOCK == 131072 and doc["rows"] == SIZES[tier], "fixed batch and input size")
    require(doc["lengths"] == [s.stop - s.start for s in chunks(SIZES[tier])], "slices")
    return doc
