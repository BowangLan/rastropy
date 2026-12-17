"""One release, a three-arm FITS and parser study, and the four-arm notebook replay."""

import itertools
import json
import random
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.development278 import run as transit

HERE = Path(__file__).resolve().parent
RAW = HERE.parent / "development209/raw"
SDSS = "199776ca1f3778deb87d0c7d3ac65ce816ce9dc5836c31d9becbfe81b4f46a84"
SEED = 2992026
CASES = {
    "literals": "Public Unit literals",
    "valid": "Recognized literals",
    "headers": "Kepler FITS unit strings",
    "quarter": "Read one Kepler file",
    "eight": "Read eight Kepler files",
    "seventeen": "Read all 17 Kepler files",
    "sdss": "Read DR12Q · 546,856 rows",
}
ARMS = ("stock", "control", "current")
STATIC = (
    "study.py",
    "driver.py",
    "worker.py",
    "replay.py",
    "literals.json",
    "measure.sh",
    "METHOD.md",
)


def orders():
    rows = list(itertools.permutations(ARMS)) * 2
    random.Random(SEED).shuffle(rows)
    return [list(ARMS), *map(list, rows)]


def manifest():
    files = [
        *(HERE / k for k in STATIC),
        ROOT / "rust/src/lib.rs",
        ROOT / "rust/src/unit_text.rs",
        ROOT / "src/rastropy/_unit_text.py",
        ROOT / "src/rastropy/_config.py",
        ROOT / "src/rastropy/__init__.py",
        ROOT / "build.rs",
        ROOT / "Cargo.toml",
        ROOT / "pyproject.toml",
    ]
    return {**transit.inputs(), **{str(p.relative_to(ROOT)): sha(p) for p in files}}


def paths(out):
    files = json.loads((transit.K / "data.json").read_bytes())
    k = [RAW / path for path in files if path.endswith(".fits")]
    require(len(k) == 17 and all(sha(RAW / p) == d for p, d in files.items()), "Kepler inputs")
    catalog = out / "Superset_DR12Q.fits"
    require(sha(catalog) == SDSS, "SDSS")
    return k, catalog
