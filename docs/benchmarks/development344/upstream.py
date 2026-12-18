"""Run the installed Gammapy region tests against one implementation at a time."""

import json
import os
import sys
from contextlib import nullcontext
from pathlib import Path

import pytest
from astropy.utils import data, iers
from gammapy.maps import region

from docs.benchmarks.development320.worker import check


class Record:
    def __init__(self):
        self.episodes = []

    def pytest_runtest_logreport(self, report):
        self.episodes.append(
            [report.nodeid.split("region/tests/")[-1], report.when, report.outcome]
        )


def main(role, target):
    if role not in ("stock", "scoped"):
        raise ValueError(role)
    data.conf.allow_internet = False
    iers.conf.auto_download = False
    check(Path(os.environ["GAMMAPY_DATA"]))
    plugin = Record()
    active = role == "scoped"
    if active:
        import rastropy as rt

    tests = Path(region.__file__).parent / "tests"
    with (
        rt.capture_dispatch() if active else nullcontext() as calls,
        rt.accelerate_gammapy_regions(maps=True) if active else nullcontext(),
        rt.accelerate_wcs_copies() if active else nullcontext(),
    ):
        rc = pytest.main(
            ["-q", "--tb=short", "-p", "no:cacheprovider", str(tests)], plugins=[plugin]
        )
    if rc:
        raise SystemExit(rc)
    if len(plugin.episodes) != 56 * 3 or any(e[-1] != "passed" for e in plugin.episodes):
        raise AssertionError("Expected all 56 tests, including the two H.E.S.S. event tests")
    print(calls)
    target.write_text(json.dumps(plugin.episodes, indent=2) + "\n")


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]))
