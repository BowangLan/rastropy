"""SDSS data, model and timing design for the LambdaCDM comparison."""

import json
from pathlib import Path
from typing import NamedTuple

from docs.benchmarks.development275.schedule import orders as balanced
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development357.run import INPUTS

HERE = Path(__file__).resolve().parent
ARMS = ("stock", "repeat", "unique", "current")
SEED = 3662026
METHODS = ("lookback_time", "comoving_distance", "absorption_distance")
CLOCKS = ("job", "calculate", *METHODS)
VERSIONS = ["7.2.4", "2.5.5", "1.18.1"]
SOURCES = (
    "Cargo.lock",
    "Cargo.toml",
    "build.rs",
    "pyproject.toml",
    "uv.lock",
    "rust/src/lib.rs",
    "rust/src/curved_distance.rs",
    "rust/src/quadrature.rs",
    "rust/src/short_stack_mad.rs",
    "src/rastropy/__init__.py",
    "src/rastropy/_curved_distances.py",
    "src/rastropy/_flat_distance.py",
    "src/rastropy/_config.py",
    "src/rastropy/_compat.py",
    "examples/sdss_cosmic_time.py",
    "examples/sdss_redshift_maps.py",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development309/run.py",
    "docs/benchmarks/development357/run.py",
    "docs/benchmarks/development357/download.py",
    "docs/benchmarks/development366/PROOF.md",
    "docs/benchmarks/development366/METHOD.md",
    "docs/benchmarks/development366/study.py",
    "docs/benchmarks/development366/run.py",
    "docs/benchmarks/development366/outcomes.py",
    "docs/benchmarks/development366/reference.py",
    "docs/benchmarks/development366/reference.jsonl",
    "docs/benchmarks/development366/measure.sh",
    ".github/workflows/sdss-distances.yml",
)


class Trial(NamedTuple):
    source: str
    field: str
    rows: int
    blocks: int

    @property
    def name(self):
        return INPUTS[self.source][0] + ".fits"

    @property
    def options(self):
        return dict(
            field=self.field,
            paired=self.source == "medium",
            limit=self.rows if self.rows == 16384 else None,
        )


TRIALS = {
    "standard": Trial("medium", "Z_PIPE", 16384, 5),
    "visual": Trial("medium", "Z_VI", 324424, 4),
    "pipeline": Trial("medium", "Z_PIPE", 324424, 4),
    "large": Trial("large", "Z", 750140, 3),
    "super": Trial("super", "Z_PIPE", 1158118, 3),
}
TASKS = tuple(TRIALS)


def orders(tier):
    return balanced(ARMS, TRIALS[tier].blocks)


def route(arm):
    if arm != "current":
        return {}
    return {f"cosmology.LambdaCDM.{k}|rust|ordered quadrature": 1 for k in METHODS}


def truth(tier):
    record = (HERE / "reference.jsonl").read_bytes().splitlines()[TASKS.index(tier)]
    entry = json.loads(record)[tier]
    case = TRIALS[tier]
    require(entry["file"] == case.name and entry["options"] == case.options, "case")
    require(entry["sample"]["count"] == case.rows, "selection")
    return entry
