"""Fixed five-way design for the costs of closing FT2 tables and computing positions."""

import random

from docs.benchmarks.development363.stage import FILES
from docs.benchmarks.development363.study import LABEL
from docs.benchmarks.development363.study import SOURCES as EARTH

SEED = 3642026
BLOCKS = dict(standard=4, medium=3, large=2, super=2)
TASKS = tuple(BLOCKS)
ARMS = ("stock", "repeat", "geodetic", "close", "both")
GEODETIC = ("geodetic", "both")
CLOSE = ("close", "both")
SCOPED = ARMS[2:]
FIELDS = "fits.HDUList.close|rust|column copies"
SOURCES = (
    *EARTH,
    "rust/src/hstack.rs",
    "src/rastropy/_fits_detach.py",
    "docs/benchmarks/development364/fields.json",
    "docs/benchmarks/development364/storage.py",
    "docs/benchmarks/development364/study.py",
    "docs/benchmarks/development364/stage.py",
    "docs/benchmarks/development364/close.py",
    "docs/benchmarks/development364/run.py",
    "docs/benchmarks/development364/PROOF.md",
    "docs/benchmarks/development364/METHOD.md",
    "docs/benchmarks/development364/measure.sh",
    ".github/workflows/fermi-columns.yml",
)


def orders(tier):
    """Every arm occurs twice at each position and after each other arm per block."""
    rng = random.Random(SEED + TASKS.index(tier))
    result = []
    for _ in range(BLOCKS[tier]):
        labels = list(ARMS)
        rng.shuffle(labels)
        group = [[labels[(i + k) % 5] for k in (0, 1, 4, 2, 3)] for i in range(5)]
        group += [row[::-1] for row in group]
        rng.shuffle(group)
        result.extend(group)
    return result


def route(tier, arm):
    calls = {}
    if arm in CLOSE:
        calls["close"] = {FIELDS: len(FILES[tier])}
        calls["job"] = calls["close"].copy()
    if arm in GEODETIC:
        calls.setdefault("job", {})[LABEL] = 1
    return calls
