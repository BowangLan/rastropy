"""Compare the installed Gammapy modeling tests with and without the scope."""

import hashlib
import json
import os
import sys
from collections import Counter
from pathlib import Path

import gammapy
import pytest

FILES = (
    "tests/test_covariance.py",
    "tests/test_parameter.py",
    "tests/test_fit.py",
    "models/tests/test_core.py",
    "models/tests/test_management.py",
)


class Observer:
    def __init__(self, active):
        self.active = active
        self.rows = []
        self.dispatch = Counter()

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_call(self, item):
        if not self.active:
            yield
            return
        from gammapy.modeling import Covariance

        import rastropy as rt

        bindings = Covariance.get_subcovariance, Covariance.set_subcovariance
        with rt.capture_dispatch() as log, rt.accelerate_gammapy_covariance():
            yield
        assert bindings == (Covariance.get_subcovariance, Covariance.set_subcovariance)
        self.dispatch.update(log)

    def pytest_runtest_logreport(self, report):
        if report.when == "call" or report.outcome != "passed":
            self.rows.append(
                (
                    report.nodeid.split("/")[-1],
                    report.when,
                    report.outcome,
                    hasattr(report, "wasxfail"),
                )
            )


def main():
    mode = sys.argv[1]
    assert mode in ("stock", "scoped")
    assert not os.environ.get("GAMMAPY_DATA")
    from astropy.utils import data, iers

    data.conf.allow_internet = False
    iers.conf.auto_download = False
    root = Path(gammapy.__file__).parent / "modeling"
    files = [root / file for file in FILES]
    watch = Observer(mode == "scoped")
    status = pytest.main(
        ["--noconftest", "-p", "no:cacheprovider", "-q", "--tb=short", *map(str, files)],
        plugins=[watch],
    )
    record = dict(
        files={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
        counts=Counter(r[2] for r in watch.rows),
        digest=hashlib.sha256(json.dumps(watch.rows).encode()).hexdigest(),
        calls={"|".join(k): v for k, v in watch.dispatch.items()},
    )
    assert ("rastropy" in sys.modules) == watch.active
    assert bool(watch.dispatch) == watch.active
    Path(sys.argv[2]).write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    raise SystemExit(status)


if __name__ == "__main__":
    main()
