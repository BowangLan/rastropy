"""Compare every installed Astropy unit test in two fresh Python processes."""

import hashlib
import json
import sys
from collections import Counter
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
import pytest
from astropy import units as u


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Observer:
    def __init__(self):
        self.rows = []

    def pytest_runtest_logreport(self, report):
        self.rows.append(
            [report.nodeid, report.when, report.outcome, getattr(report, "wasxfail", None)]
        )


def run(mode, out):
    assert __debug__ and mode in ("stock", "scoped")
    assert astropy.__version__ == "7.2.4" and np.__version__ == "2.5.5"
    tests = Path(u.__file__).parent / "tests"
    paths = sorted(tests.glob("test_*.py"))
    archive = {p.name: sha(p) for p in [tests.parents[1] / "conftest.py", *paths]}
    original = (vars(u.Quantity)["__new__"], u.Quantity.__array_function__)
    observer = Observer()
    context, trace = nullcontext(), nullcontext({})
    if mode == "scoped":
        import rastropy as rt
        from rastropy import _native

        assert _native.build_info()["profile"] == "release"
        context, trace = rt.accelerate_quantities(), rt.capture_dispatch()
    with context as scope, trace as routes:
        status = pytest.main(
            ["-q", "--tb=short", f"--confcutdir={tests.parents[1]}", *map(str, paths)],
            plugins=[observer],
        )
    assert original == (vars(u.Quantity)["__new__"], u.Quantity.__array_function__)
    if scope is not None:
        assert scope.restored
    out.write_text(
        json.dumps(
            dict(
                sources=archive,
                status=int(status),
                outcomes=observer.rows,
                routes={"|".join(k): v for k, v in routes.items()},
            ),
            sort_keys=True,
        )
    )


def compare(folder):
    docs = [json.loads((folder / f"{arm}.json").read_bytes()) for arm in ("stock", "scoped")]
    a, b = docs
    assert a["outcomes"] and a["outcomes"] == b["outcomes"]
    assert a["sources"] and a["sources"] == b["sources"]
    assert a["status"] == b["status"] == 0
    assert not a["routes"] and b["routes"]
    print(
        json.dumps(
            dict(
                sources=a["sources"],
                phases=dict(Counter(when + "|" + outcome for _, when, outcome, _ in a["outcomes"])),
                outcomes_sha256=hashlib.sha256(json.dumps(a["outcomes"]).encode()).hexdigest(),
                routes=b["routes"],
            ),
            sort_keys=True,
            indent=2,
        )
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if sys.argv[1] == "compare":
        compare(Path(sys.argv[2]))
    else:
        run(sys.argv[1], Path(sys.argv[2]))
