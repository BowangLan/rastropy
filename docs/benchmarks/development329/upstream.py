"""Run Astropy's original table grouping tests in an isolated stock or scoped interpreter."""

import hashlib
import sys
from contextlib import ExitStack
from pathlib import Path

import astropy
import pytest


class Outcomes:
    def __init__(self):
        self.events = []

    def pytest_runtest_logreport(self, report):
        self.events.append((report.nodeid, report.when, report.outcome))


def run(arm):
    if arm not in ("scoped", "stock"):
        raise ValueError(arm)
    suite = Path(astropy.__file__).parent / "table/tests/test_groups.py"
    outcomes = Outcomes()
    with ExitStack() as stack:
        if arm == "scoped":
            import rastropy as rt

            calls = stack.enter_context(rt.capture_dispatch())
            scope = stack.enter_context(rt.accelerate_tables(aggregate=True, columns=True))
        elif "rastropy" in sys.modules:
            raise RuntimeError("stock contamination")
        status = pytest.main(
            [
                "--noconftest",
                "-p",
                "astropy.table.tests.conftest",
                "-p",
                "no:cacheprovider",
                "-q",
                "--tb=short",
                "--hypothesis-seed=3292026",
                str(suite),
            ],
            plugins=[outcomes],
        )
    print(
        "Outcomes", len(outcomes.events), hashlib.sha256(repr(outcomes.events).encode()).hexdigest()
    )
    if arm == "scoped":
        if not scope.restored:
            raise RuntimeError("bindings not restored")
        print("Calls", dict(calls))
    elif "rastropy" in sys.modules:
        raise RuntimeError("stock contamination")
    return status


if __name__ == "__main__":
    raise SystemExit(run(sys.argv[1]))
