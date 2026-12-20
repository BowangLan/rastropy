"""Compare installed Astropy FITS tests under the ordinary and scoped classes."""

import json
import sys
from contextlib import nullcontext
from pathlib import Path

import astropy
import pytest
from astropy.io.fits import BinTableHDU, FITS_rec
from astropy.utils import data

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development304.upstream import Outcomes

SUITES = ("table", "hdulist", "connect", "convenience", "structured", "checksum", "uint")


def run(arm, output):
    require(arm in ("stock", "scope") and __debug__, "arm or assertions")
    data.conf.allow_internet = False
    root = Path(astropy.__file__).parent / "io/fits/tests"
    before = BinTableHDU._close, FITS_rec.__del__
    observed = Outcomes()
    with (
        rt.capture_dispatch() as calls,
        rt.accelerate_fits_close() if arm == "scope" else nullcontext(),
    ):
        require((BinTableHDU._close is not before[0]) == (arm == "scope"), "activation")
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
                *(str(root / f"test_{k}.py") for k in SUITES),
            ],
            plugins=[observed],
        )
    require((BinTableHDU._close, FITS_rec.__del__) == before, "descriptor restoration")
    require(observed.state and (arm == "scope" or not calls), "coverage or reference dispatch")
    print(calls)
    output.write_text(json.dumps(sorted(observed.state)) + "\n")
    return status


if __name__ == "__main__":
    sys.exit(run(sys.argv[1], Path(sys.argv[2])))
