"""Run unmodified installed tests in an isolated process for each arm."""

import json
import sys
from contextlib import nullcontext
from pathlib import Path

import astropy
import photutils
import pytest

import rastropy
from docs.benchmarks.development275.schedule import require


class Outcomes:
    def __init__(self):
        self.state = []

    def pytest_runtest_logreport(self, report):
        self.state.append(
            [
                report.nodeid.split("site-packages/")[-1],
                report.when,
                report.outcome,
                hasattr(report, "wasxfail"),
            ]
        )


def main(arm, output):
    require(arm in ("stock", "scope") and __debug__, "arm or assertions")
    a = Path(astropy.__file__).parent
    p = Path(photutils.__file__).parent
    files = [
        a / "nddata/tests/test_utils.py",
        p / "centroids/tests/test_core.py",
        p / "utils/tests/test_cutouts.py",
        p / "utils/tests/test_overlap.py",
    ]
    record = Outcomes()
    with (
        rastropy.capture_dispatch() as calls,
        rastropy.accelerate_cutouts(photutils=True) if arm == "scope" else nullcontext(),
    ):
        status = pytest.main(
            [
                "-q",
                "-c",
                "/dev/null",
                "--noconftest",
                "--disable-warnings",
                "--tb=short",
                *map(str, files),
            ],
            plugins=[record],
        )
    print(calls)
    require(record.state and bool(calls) == (arm == "scope"), "test or routing")
    if arm == "scope":
        require(calls["nddata.overlap_slices", "rust", "intervals"] > 0, "no native slices")
        require(
            calls["photutils.centroid_sources", "rust", "center of mass"] > 0, "no native centroids"
        )
    output.write_text(json.dumps(sorted(record.state)) + "\n")
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], Path(sys.argv[2])))
