"""One release and two paired studies of FITS card access."""

import json
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.development278 import run as transit

HERE = Path(__file__).resolve().parent
RAW = HERE.parent / "development209/raw"
SDSS = "199776ca1f3778deb87d0c7d3ac65ce816ce9dc5836c31d9becbfe81b4f46a84"
CASES = ("quarter", "eight", "seventeen", "sdss", "metadata")
ARMS = transit.ARMS
STATIC = ("study.py", "worker.py", "driver.py", "replay.py", "measure.sh", "METHOD.md")


def orders():
    from docs.benchmarks.development275.schedule import orders

    return [list(ARMS), *orders(ARMS, 4)]


def manifest():
    files = [
        *(HERE / k for k in STATIC),
        ROOT / "rust/src/lib.rs",
        ROOT / ".github/workflows/fits-fields.yml",
        ROOT / "rust/src/unit_text.rs",
        *(
            ROOT / "rust/src" / (name + ".rs")
            for name in (
                "fits_image",
                "fits_bits",
                "fits_columns",
                "fits_text",
                "fits_fields",
                "bls",
            )
        ),
        *(
            ROOT / "src/rastropy" / ("_" + name + ".py")
            for name in (
                "fits_image",
                "fits_bits",
                "fits_columns",
                "fits_text",
                "fits_fields",
                "bls_scope",
            )
        ),
        ROOT / "docs/benchmarks/development275/schedule.py",
        ROOT / "docs/benchmarks/development215/notebook/pyproject.toml",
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
