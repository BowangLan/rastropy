"""Run unmodified installed tests in an isolated process for each arm."""

import json
import sys
from contextlib import nullcontext
from pathlib import Path

import astropy
import pytest
from astropy.utils import data, iers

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
    iers.conf.auto_download = False
    data.conf.allow_internet = False
    files = [a / "wcs/tests"]
    record = Outcomes()
    with (
        rastropy.capture_dispatch() as calls,
        rastropy.accelerate_wcs_headers() if arm == "scope" else nullcontext(),
    ):
        status = pytest.main(
            [
                "-q",
                "-c",
                "/dev/null",
                "--confcutdir",
                str(files[0]),
                "-p",
                "no:cacheprovider",
                "-m",
                "not remote_data",
                "--disable-warnings",
                "--tb=short",
                *map(str, files),
            ],
            plugins=[record],
        )
    print(calls)
    require(record.state and (arm == "scope" or not calls), "test or routing")
    if arm == "scope":
        require(
            sum(v for k, v in calls.items() if k[:2] == ("wcs.init", "rust")) > 0, "no native calls"
        )
    output.write_text(json.dumps(sorted(record.state)) + "\n")
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], Path(sys.argv[2])))
