"""Compare pinned Astropy unit tests in two isolated processes."""

import json
import sys
from contextlib import nullcontext
from pathlib import Path

import astropy
import pytest

import rastropy as rt


class Outcomes:
    def __init__(self):
        self.data = []

    def pytest_runtest_logreport(self, report):
        key = report.nodeid.rsplit("/units/tests/", 1)[-1]
        self.data.append((key, report.when, report.outcome, hasattr(report, "wasxfail")))


if __name__ == "__main__":
    arm, output = sys.argv[1:]
    assert arm in ("stock", "scope") and __debug__
    tests = Path(astropy.__file__).parent / "units/tests"
    suites = sorted(tests.glob("test_*.py"))
    assert len(suites) == 20
    outcomes = Outcomes()
    with (
        rt.capture_dispatch() as counts,
        rt.accelerate_unit_parsing() if arm == "scope" else nullcontext(),
    ):
        status = pytest.main(
            ["-q", "--tb=short", "--disable-warnings", "-c", "/dev/null", *map(str, suites)],
            plugins=[outcomes],
        )
    print(counts)
    assert bool(sum(n for (_, route, _), n in counts.items() if route == "rust")) == (
        arm == "scope"
    )
    assert outcomes.data and all(key.startswith("test_") for key, *_ in outcomes.data)
    Path(output).write_text(json.dumps(sorted(outcomes.data), indent=1))
    sys.exit(status)
