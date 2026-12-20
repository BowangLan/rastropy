"""Run both backend comparisons for every name in the pinned source survey."""

import argparse
import json
import os
import sys
from pathlib import Path

import pytest

from .survey import ROOT, check_pairs, coverage, ranking

HERE = Path(__file__).resolve().parent
SUITES = [
    HERE / "test_direct.py",
    HERE / "test_consumers.py",
    HERE / "test_recurrent.py",
    HERE / "test_tail.py",
    ROOT / "docs/benchmarks/development256/test_project_calls.py",
    HERE / "test_remaining.py",
]


class Outcomes:
    def __init__(self):
        self.cases = {}
        self.passed = []
        self.incomplete = []
        self.events = {}

    @pytest.hookimpl(wrapper=True)
    def pytest_runtest_call(self, item):
        from rastropy import capture_dispatch

        with capture_dispatch() as seen:
            result = yield
        self.events[self.cases[item.nodeid]] = sorted([*k, n] for k, n in seen.items())
        return result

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
        check_pairs(names, self.events.keys())
        for (name, mode), calls in self.events.items():
            if mode == "astropy" and any(call[1] == "rust" for call in calls):
                raise ValueError(f"Rust dispatch during reference comparison for {name}")

    def observations(self, names):
        self.verify(names)
        return {
            name: {mode: self.events[name, mode] for mode in ("auto", "astropy")}
            for name in sorted(names)
        }


def main():
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, help="Write checked dispatch observations as JSON")
    parser.add_argument(
        "--tutorials", action="store_true", help="Include the seven notebook collections"
    )
    args = parser.parse_args()
    os.environ.setdefault("MPLBACKEND", "Agg")
    from astropy.utils import iers

    survey = coverage()
    names = [row["target"] for row in ranking()]
    suites = list(SUITES)
    if args.tutorials:
        from docs.benchmarks.development368.survey import new_names

        names.extend(new_names())
        suites.append(HERE / "test_tutorial_calls.py")
    results = Outcomes()
    with iers.conf.set_temp("auto_download", False):
        status = pytest.main(
            ["-q", "--tb=short", "-p", "no:cacheprovider", *map(str, suites)],
            plugins=[results],
        )
    if status:
        return status
    observations = results.observations(names)
    direct = sum(any(call[1] == "rust" for call in row["auto"]) for row in observations.values())
    if args.report:
        args.report.write_text(json.dumps(observations, indent=2) + "\n")
    print(f"Both backends passed for all {len(names)} names in the pinned survey.")
    print(f"{direct} automatic comparisons recorded at least one Rust dispatch.")
    print(f"The original frequency sample contained {survey['tested_names']} names.")
    print("Project                  Sample sites    Total    Held out")
    for project, row in survey["projects"].items():
        print(f"{project:24} {row['tested_sites']:12} {row['sites']:8} {row['heldout_sites']:11}")
    print(f"Sites in that sample {survey['tested_sites']}/{survey['source_sites']}")
    print(f"Mean held-out fraction for the original ranking {survey['heldout_mean_fraction']:.1%}")
    print("These are counts in source code. They do not measure native execution or speed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
