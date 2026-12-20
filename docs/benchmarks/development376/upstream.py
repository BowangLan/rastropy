"""Compare installed Astropy FITS tests under the ordinary and unsigned getdata bindings."""

import json
import sys
from contextlib import nullcontext
from pathlib import Path

import astropy
import pytest
from astropy.io import fits
from astropy.io.fits import convenience
from astropy.utils import data

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development304.upstream import Outcomes
from docs.benchmarks.development364.upstream import SUITES as TABLE
from docs.benchmarks.development369.upstream import SUITES as KEYWORDS

SUITES = sorted({*TABLE, *KEYWORDS, "groups"})


def run(arm, output):
    require(arm in ("stock", "scope") and __debug__, "arm or assertions")
    data.conf.allow_internet = False
    root = Path(astropy.__file__).parent / "io/fits/tests"
    before = fits.getdata, convenience.getdata
    observed = Outcomes()
    with (
        rt.capture_dispatch() as calls,
        rt.accelerate_fits_getdata(unsigned=True) if arm != "stock" else nullcontext(),
    ):
        require((fits.getdata is not before[0]) == (arm != "stock"), "activation")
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
    require((fits.getdata, convenience.getdata) == before, "descriptor restoration")
    require(observed.state and (arm != "stock" or not calls), "coverage or reference dispatch")
    print(calls)
    output.write_text(json.dumps(sorted(observed.state)) + "\n")
    return status


if __name__ == "__main__":
    sys.exit(run(sys.argv[1], Path(sys.argv[2])))
