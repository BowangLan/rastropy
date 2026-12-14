"""Run the upstream Python tests offline in a fresh process per condition."""

import argparse
import json
from contextlib import nullcontext
from pathlib import Path

import astropy
import pytest
from astropy.utils import iers


class Outcomes:
    def __init__(self):
        self.cases = []

    def pytest_runtest_logreport(self, report):
        if report.when == "call" or report.outcome != "passed":
            self.cases.append(
                [
                    report.nodeid.split("/")[-1],
                    report.when,
                    report.outcome,
                    bool(getattr(report, "wasxfail", False)),
                ]
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=["astroplan", "astropy"])
    parser.add_argument("mode", choices=["stock", "scope"])
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.suite == "astroplan":
        import astroplan
        from astroplan.utils import _mock_remote_data

        _mock_remote_data()
        tests = Path(astroplan.__file__).parent / "tests"
        sources = sorted(tests.glob("test_*.py"))
    else:
        tests = Path(astropy.__file__).parent / "coordinates" / "tests"
        sources = [
            tests / f"test_{s}.py"
            for s in (
                "funcs",
                "solar_system",
                "icrs_observed_transformations",
                "erfa_astrom",
                "intermediate_transformations",
                "earth",
            )
        ]
    iers.conf.auto_download = False
    scope = capture = nullcontext
    if args.mode == "scope":
        import rastropy

        scope, capture = rastropy.accelerate_observing, rastropy.capture_dispatch
    events = Outcomes()
    with scope(), capture() as calls:
        code = pytest.main(
            [
                "-q",
                "--tb=short",
                "--confcutdir",
                str(tests),
                "-p",
                "no:cacheprovider",
                "-m",
                "not remote_data",
                *map(str, sources),
            ],
            plugins=[events],
        )
    output = dict(
        suite=args.suite,
        mode=args.mode,
        astropy=astropy.__version__,
        files=[s.name for s in sources],
        events=events.cases,
        routes=sorted([*key, count] for key, count in (calls or {}).items()),
    )
    if args.suite == "astroplan":
        output["astroplan"] = astroplan.__version__
    with args.output.open("x") as stream:
        json.dump(output, stream, indent=1)
        stream.write("\n")
    raise SystemExit(code)


if __name__ == "__main__":
    main()
