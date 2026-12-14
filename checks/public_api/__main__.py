"""Run both backend comparisons for every independently selected survey name."""

import os
import sys
from pathlib import Path

import pytest

from .survey import ROOT, check_pairs, coverage

HERE = Path(__file__).resolve().parent
SUITES = [
    HERE / "test_direct.py",
    HERE / "test_consumers.py",
    HERE / "test_recurrent.py",
    HERE / "test_tail.py",
    ROOT / "docs/benchmarks/development256/test_project_calls.py",
]


class Outcomes:
    def __init__(self):
        self.cases = {}
        self.passed = []
        self.incomplete = []

    def pytest_collection_finish(self, session):
        for item in session.items:
            args = item.callspec.params
            (name,) = (args[k] for k in ("name", "key", "target") if k in args)
            if item.nodeid in self.cases:
                raise ValueError(f"Duplicate test {item.nodeid}")
            self.cases[item.nodeid] = ("astropy." + name, args["backend"])

    def pytest_runtest_logreport(self, report):
        if not report.passed or hasattr(report, "wasxfail"):
            self.incomplete.append(report.nodeid)
        elif report.when == "call":
            self.passed.append(self.cases[report.nodeid])

    def verify(self, names):
        if self.incomplete:
            raise ValueError(f"Incomplete comparisons {self.incomplete}")
        check_pairs(names, self.cases.values())
        check_pairs(names, self.passed)


def main():
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    os.environ.setdefault("MPLBACKEND", "Agg")
    from astropy.utils import iers

    survey = coverage()
    results = Outcomes()
    with iers.conf.set_temp("auto_download", False):
        status = pytest.main(
            ["-q", "--tb=short", "-p", "no:cacheprovider", *map(str, SUITES)],
            plugins=[results],
        )
    if status:
        return status
    results.verify(survey["names"])
    print(f"Both backends passed for {survey['tested_names']} of {survey['source_names']} names.")
    print("Project                 Matched sites    Total    Held out")
    for project, row in survey["projects"].items():
        print(f"{project:24} {row['tested_sites']:12} {row['sites']:8} {row['heldout_sites']:11}")
    print(f"Source sites covered by name {survey['tested_sites']}/{survey['source_sites']}")
    print(f"Mean held-out fraction for the original ranking {survey['heldout_mean_fraction']:.1%}")
    print("These are counts in source code. They do not measure native execution or speed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
