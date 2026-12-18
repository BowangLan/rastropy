"""Offline checks of installed Astropy and downstream Specutils test modules."""

import hashlib
import json
import random
import sys
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
import pytest
import specutils
from astropy.modeling.models import Gaussian1D
from astropy.utils.data import conf


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


class Outcome:
    def __init__(self):
        self.cases = []
        self.notices = []

    def pytest_runtest_logreport(self, report):
        if report.when == "call" or report.outcome != "passed":
            self.cases.append(
                (
                    report.nodeid.split("/")[-1],
                    report.when,
                    report.outcome,
                    hasattr(report, "wasxfail"),
                )
            )

    def pytest_warning_recorded(self, warning_message, when, nodeid, location):
        cls = warning_message.category
        self.notices.append(
            (
                nodeid.split("/")[-1],
                when,
                cls.__module__,
                cls.__name__,
                str(warning_message.message),
            )
        )


def digest(value):
    return hashlib.sha256(value).hexdigest()


def run(mode, output):
    files = {}
    for pkg, names in (
        (astropy, ("modeling/tests/test_functional_models.py", "modeling/tests/test_fitters.py")),
        (specutils, ("tests/test_fitting.py", "tests/test_continuum.py")),
    ):
        for name in names:
            files[f"{pkg.__name__}/{name}"] = Path(pkg.__file__).parent / name
    original = Gaussian1D.evaluate, Gaussian1D.fit_deriv
    random.seed(3122026)
    np.random.seed(3122026)
    observer = Outcome()
    require("rastropy" not in sys.modules, "isolation")
    if mode == "current":
        import rastropy

    with (
        conf.set_temp("allow_internet", False),
        rastropy.accelerate_gaussians() if mode == "current" else nullcontext() as scope,
    ):
        code = pytest.main(
            [
                "-q",
                "--tb=short",
                "-p",
                "no:cacheprovider",
                "-m",
                "not remote_data",
                *(str(f) for f in files.values()),
            ],
            plugins=[observer],
        )
    require(original == (Gaussian1D.evaluate, Gaussian1D.fit_deriv), "restoration")
    require(("rastropy" in sys.modules) == (mode == "current"), "isolation")
    require(code == 0, "upstream failure")
    record = dict(
        files={n: digest(path.read_bytes()) for n, path in files.items()},
        versions={p.__name__: p.__version__ for p in (astropy, np, pytest, specutils)},
        counts={v: sum(r[2] == v for r in observer.cases) for v in ("passed", "skipped", "failed")},
        notices=len(observer.notices),
        outcomes=digest(json.dumps(observer.cases).encode()),
        warnings=digest(json.dumps(observer.notices).encode()),
    )
    if mode == "current":
        require(scope.restored, "scope exit")
        require(record == json.loads((output / "stock.json").read_bytes()), "different outcomes")
        record["counters"] = dict(
            lines=scope.lines,
            derivatives=scope.derivatives,
            grids=scope.grids,
            fallbacks=scope.fallbacks,
            restored=scope.restored,
        )
    output.mkdir(exist_ok=True, parents=True)
    (output / f"{mode}.json").write_text(json.dumps(record, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    arm = sys.argv[1]
    require(arm in ("stock", "current"), "role")
    run(arm, Path(sys.argv[2]))
