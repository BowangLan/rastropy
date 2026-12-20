"""Predeclare paired EarthLocation trials on the real observatory and FT2 tasks."""

import json
import random
from itertools import permutations

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development363.stage import DATA, FILES, HERE, SIZES

TASKS = tuple(SIZES)
ARMS = ("stock", "repeat", "current")
SEED = 3632026
BLOCKS = dict(sites=8, standard=8, medium=6, large=4, super=4)
BATCH = 31
LABEL = "coordinates.EarthLocation.from_geodetic|rust|ellipsoid"
VERSIONS = ["7.2.4", "2.5.5", "2.0.1.5", "2.0.1"]
SOURCES = (
    "Cargo.lock",
    "Cargo.toml",
    "build.rs",
    "pyproject.toml",
    "uv.lock",
    "rust/src/lib.rs",
    "rust/src/geodetic.rs",
    "rust/src/short_stack_mad.rs",
    "src/rastropy/__init__.py",
    "src/rastropy/_config.py",
    "src/rastropy/_compat.py",
    "src/rastropy/_unit_system.py",
    "src/rastropy/_quantity_scope.py",
    "src/rastropy/_coordinate_text.py",
    "src/rastropy/coordinates/__init__.py",
    "src/rastropy/coordinates/_geodetic.py",
    "examples/fermi_earth.py",
    "examples/observatory_sites.py",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development309/run.py",
    "docs/benchmarks/development363/PROOF.md",
    "docs/benchmarks/development363/METHOD.md",
    "docs/benchmarks/development363/inputs.json",
    "docs/benchmarks/development363/expected.json",
    "docs/benchmarks/development363/reference.jsonl",
    "docs/benchmarks/development363/reference.py",
    "docs/benchmarks/development363/stage.py",
    "docs/benchmarks/development363/study.py",
    "docs/benchmarks/development363/measure.sh",
    "docs/benchmarks/development363/run.py",
    "docs/benchmarks/development363/outcomes.py",
    ".github/workflows/geodetic.yml",
)


def truth(tier):
    docs = [json.loads(line) for line in (HERE / "reference.jsonl").read_bytes().splitlines()]
    require([list(row) for row in docs] == [[k] for k in TASKS], "tier order")
    item = docs[TASKS.index(tier)][tier]
    require(item["rows"] == SIZES[tier], "size")
    require(item["inputs"] == {k: DATA[k]["sha256"] for k in FILES[tier]}, "input hashes")
    return {**item, **json.loads((HERE / "expected.json").read_bytes())[tier]}


def clocks(tier):
    return ("job", "registry", "call", "vector") if tier == "sites" else ("job", "call")


def orders(tier):
    rng = random.Random(SEED)
    result = []
    for _ in range(BLOCKS[tier]):
        group = [list(p) for p in permutations(ARMS)]
        rng.shuffle(group)
        result.extend(group)
    return result


def route(tier, arm):
    if arm != "current":
        return {}
    if tier == "sites":
        return {"job": {LABEL: 113}, "call": {LABEL: 113}, "vector": {LABEL: BATCH}}
    return {"job": {LABEL: 1}}
