"""Compare the installed Astropy index tests and require unaltered bindings."""

import json
import sys
from contextlib import nullcontext
from pathlib import Path

import pytest
from astropy.table import index

from docs.benchmarks.development347.measure import bindings


class Results:
    def __init__(self):
        self.values = []

    def pytest_runtest_logreport(self, report):
        self.values.append([report.nodeid.split("test_index.py")[-1], report.when, report.outcome])


def main(mode, dest):
    if mode not in ("stock", "rust"):
        raise ValueError(mode)
    active = mode == "rust"
    if active:
        import rastropy as rt
    path = Path(index.__file__).with_name("tests") / "test_index.py"
    initial = bindings()
    results = Results()
    with (
        rt.capture_dispatch() if active else nullcontext() as calls,
        rt.accelerate_index_lookup() if active else nullcontext(),
        rt.accelerate_indexed_slicing() if active else nullcontext(),
    ):
        code = pytest.main(
            ["-q", "--tb=short", "-p", "no:cacheprovider", str(path)], plugins=[results]
        )
    if code:
        raise SystemExit(code)
    if bindings() != initial or not results.values:
        raise AssertionError("No test outcomes or bindings changed")
    print(calls)
    dest.write_text(json.dumps(results.values, indent=2) + "\n")


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]))
