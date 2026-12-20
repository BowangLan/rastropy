"""Compare installed Table and FITS tests in fresh interpreters, including teardown."""

import json
import sys
from contextlib import nullcontext
from pathlib import Path

import astropy
import pytest
from astropy.io.fits import BinTableHDU, FITS_rec
from astropy.table import QTable, Table
from astropy.utils import data, iers

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development304.upstream import Outcomes
from docs.benchmarks.development364.upstream import SUITES


def bindings():
    return Table._init_from_ndarray, QTable._init_from_ndarray, BinTableHDU._close, FITS_rec.__del__


def run(suite, arm, output):
    require(suite in ("table", "fits") and arm in ("stock", "scope") and __debug__, "arguments")
    iers.conf.auto_download = data.conf.allow_internet = False
    package = Path(astropy.__file__).parent
    root = package / ("table/tests" if suite == "table" else "io/fits/tests")
    paths = [root] if suite == "table" else [root / f"test_{k}.py" for k in SUITES]
    before = bindings()
    observed = Outcomes()
    with (
        rt.capture_dispatch() as calls,
        rt.accelerate_table_records() if arm == "scope" else nullcontext(),
        rt.accelerate_fits_close() if arm == "scope" else nullcontext(),
    ):
        changes = [f is not g for f, g in zip(before, bindings(), strict=True)]
        require(changes == [arm == "scope"] * 3 + [False], "activation")
        status = pytest.main(
            [
                "-q",
                "-c",
                "/dev/null",
                "--confcutdir",
                str(root),
                "-p",
                "no:cacheprovider",
                "-m",
                "not remote_data and not hugemem",
                "--disable-warnings",
                "--tb=short",
                *map(str, paths),
            ],
            plugins=[observed],
        )
    require(bindings() == before, "descriptor restoration")
    require(observed.state and (arm == "scope" or not calls), "coverage or routing")
    print(calls)
    output.write_text(json.dumps(sorted(observed.state)) + "\n")
    return status


if __name__ == "__main__":
    sys.exit(run(sys.argv[1], sys.argv[2], Path(sys.argv[3])))
