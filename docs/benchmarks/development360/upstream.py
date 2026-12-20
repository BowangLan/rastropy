"""Run the installed Astropy WCS tests in an isolated process for each arm."""

import json
import sys
from contextlib import nullcontext
from pathlib import Path

import astropy
import pytest
from astropy.utils import data, iers

import rastropy
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development304.upstream import Outcomes


def main(arm, output):
    require(arm in ("stock", "scope") and __debug__, "arm or assertions")
    tests = Path(astropy.__file__).parent / "wcs/tests"
    data.conf.allow_internet = iers.conf.auto_download = False
    record = Outcomes()
    with (
        rastropy.capture_dispatch() as calls,
        rastropy.accelerate_wcs_axes() if arm == "scope" else nullcontext(),
    ):
        status = pytest.main(
            [
                "-q",
                "-c",
                "/dev/null",
                "--confcutdir",
                str(tests),
                "-p",
                "no:cacheprovider",
                "-m",
                "not remote_data",
                "--disable-warnings",
                "--tb=short",
                str(tests),
            ],
            plugins=[record],
        )
    print(calls)
    require(record.state and (arm == "scope" or not calls), "test or routing")
    if arm == "scope":
        for method in ("wcs.WCS.celestial", "wcs.proj_plane_pixel_scales"):
            require(any(k[:2] == (method, "rust") for k in calls), f"no native calls to {method}")
    output.write_text(json.dumps(sorted(record.state)) + "\n")
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], Path(sys.argv[2])))
