"""Locked FITS files, public calls and scheduling for the wide-column comparison."""

import json
from pathlib import Path
from typing import NamedTuple

from docs.benchmarks.development275.schedule import orders as balanced
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development357.run import INPUTS

HERE = Path(__file__).resolve().parent
SEED = 3672026
ARMS = ("stock", "repeat", "copies", "current")
CLOCKS = ("table", "catalog", "close", "retained")
VERSIONS = ["7.2.4", "2.5.5"]
SOURCES = (
    "Cargo.lock",
    "Cargo.toml",
    "build.rs",
    "pyproject.toml",
    "uv.lock",
    "rust/src/lib.rs",
    "rust/src/hstack.rs",
    "rust/src/fits_text.rs",
    "src/rastropy/__init__.py",
    "src/rastropy/_config.py",
    "src/rastropy/_compat.py",
    "src/rastropy/_fits_detach.py",
    "src/rastropy/_fits_text.py",
    "src/rastropy/table/__init__.py",
    "src/rastropy/table/_records.py",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development309/run.py",
    "docs/benchmarks/development357/run.py",
    "docs/benchmarks/development357/download.py",
    "examples/sdss_redshift_maps.py",
    *(
        f"docs/benchmarks/development367/{part}"
        for part in (
            "PROOF.md",
            "METHOD.md",
            "study.py",
            "run.py",
            "outcomes.py",
            "reference.py",
            "reference.jsonl",
            "prefix.py",
            "measure.sh",
        )
    ),
    ".github/workflows/sdss-wide-fields.yml",
)


class Trial(NamedTuple):
    name: str
    size: int
    checksum: str
    rows: int
    fields: int
    header: int
    start: int
    stride: int
    strings: int
    blocks: int

    @property
    def filename(self):
        return self.name + ".fits"

    @property
    def inputs(self):
        return dict(name=self.filename, bytes=self.size, sha256=self.checksum, rows=self.rows)


TRIALS = {
    "standard": Trial(
        "prefix",
        3493440,
        "f95e35a43018c1804ebe3274cfd2e7a36392d49218e6fa2f8a544cd492add09b",
        16384,
        23,
        8640,
        17280,
        212,
        1,
        8,
    ),
    "medium": Trial(*INPUTS["medium"][:5], 8640, 17280, 212, 1, 5),
    "large": Trial(*INPUTS["large"][:5], 2880, 34560, 2290, 9, 4),
    "super": Trial(*INPUTS["super"][:5], 2880, 20160, 1723, 7, 4),
}
TASKS = tuple(TRIALS)


def orders(tier):
    return balanced(ARMS, TRIALS[tier].blocks)


def route(arm, tier):
    if arm in ("stock", "repeat"):
        return {}
    result = {"table.records|rust|column copies": 1, "fits.HDUList.close|rust|column copies": 1}
    if arm == "current":
        result["fits.decode_ascii|rust|fixed width"] = TRIALS[tier].strings
    return result


def truth(tier):
    record = (HERE / "reference.jsonl").read_bytes().splitlines()[TASKS.index(tier)]
    entry = json.loads(record)[tier]
    case = TRIALS[tier]
    require(entry["inputs"] == case.inputs and len(entry["columns"]) == case.fields, "input")
    return entry
