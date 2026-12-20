"""Compare installed Astropy FITS tests under the ordinary and scoped delayed image bindings."""

import json
import sys
from contextlib import nullcontext
from pathlib import Path

import astropy
import pytest
from astropy.io import fits
from astropy.io.fits import header
from astropy.io.fits.hdu import base
from astropy.utils import data

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development304.upstream import Outcomes
from docs.benchmarks.development373.upstream import SUITES as PREVIOUS

SUITES = sorted({*PREVIOUS, "diff", "fitscheck", "fitsdiff", "division", "fsspec"})


def bindings():
    return (
        vars(base._BaseHDU)["_readfrom_internal"],
        header._DelayedHeader.__get__,
        fits.open,
        fits.HDUList,
    )


def run(arm, output):
    require(arm in ("stock", "scope") and __debug__, "arm or assertions")
    data.conf.allow_internet = False
    root = Path(astropy.__file__).parent / "io/fits/tests"
    before = bindings()
    observed = Outcomes()
    with (
        rt.capture_dispatch() as calls,
        rt.accelerate_fits_open() if arm != "stock" else nullcontext(),
    ):
        require(
            tuple(a is not b for a, b in zip(bindings(), before, strict=True))
            == (arm != "stock", arm != "stock", False, False),
            "activation",
        )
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
    require(bindings() == before, "descriptor restoration")
    require(observed.state and (arm != "stock" or not calls), "coverage or reference dispatch")
    if arm == "scope":
        for label in ("primary", "image", "materialize header"):
            require(calls["fits.open", "rust", label] > 0, "dispatch " + label)
    print(calls)
    output.write_text(json.dumps(sorted(observed.state)) + "\n")
    return status


if __name__ == "__main__":
    sys.exit(run(sys.argv[1], Path(sys.argv[2])))
