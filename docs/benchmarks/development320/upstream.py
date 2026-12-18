"""Compare the installed Gammapy modeling tests with and without the scope."""

import hashlib
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

import gammapy
import pytest

FILES = (
    "datasets/tests/test_datasets.py",
    "modeling/models/tests/test_core.py",
    "modeling/models/tests/test_management.py",
    "modeling/tests/test_covariance.py",
    "modeling/tests/test_fit.py",
    "modeling/tests/test_scipy.py",
    "modeling/tests/test_iminuit.py",
    "datasets/tests/test_spectrum.py",
    "estimators/tests/test_parameter_estimator.py",
    "estimators/points/tests/test_sed.py",
    "stats/tests/test_fit_statistics.py",
)


class Observer:
    def __init__(self, active):
        self.active = active
        self.rows = []
        self.dispatch = Counter()
        self.warnings = []

    @pytest.hookimpl(hookwrapper=True)
    def pytest_runtest_protocol(self, item):
        # Include fixture teardown. Six tests replace Fit.confidence with
        # monkeypatch and restore it only after the test body has finished.
        if not self.active:
            yield
            return
        from gammapy.datasets import Datasets
        from gammapy.modeling import Fit
        from gammapy.modeling.covariance import Covariance
        from gammapy.stats.fit_statistics import WStatFitStatistic as W

        import rastropy as rt

        bindings = (
            Datasets.models,
            Covariance.get_subcovariance,
            Covariance.set_subcovariance,
            Fit.optimize,
            Fit.stat_profile,
            Fit.confidence,
            vars(W)["stat_sum_dataset"],
        )
        with (
            rt.capture_dispatch() as log,
            rt.accelerate_gammapy_covariance(shared_model=True),
            rt.accelerate_gammapy_fits(),
        ):
            yield
        assert bindings == (
            Datasets.models,
            Covariance.get_subcovariance,
            Covariance.set_subcovariance,
            Fit.optimize,
            Fit.stat_profile,
            Fit.confidence,
            vars(W)["stat_sum_dataset"],
        )
        self.dispatch.update(log)

    def pytest_warning_recorded(self, warning_message, when, nodeid, location):
        category = warning_message.category
        self.warnings.append(
            (
                nodeid.split("/")[-1],
                when,
                category.__module__,
                category.__name__,
                re.sub(
                    r"(?<=This process \(pid=)\d+(?=\) is multi-threaded)",
                    "<pid>",
                    str(warning_message.message),
                ),
            )
        )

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
    root = Path(gammapy.__file__).parent
    files = [root / file for file in FILES]
    watch = Observer(mode == "scoped")
    status = pytest.main(
        [
            "--noconftest",
            "-p",
            "gammapy.conftest",
            "-p",
            "no:cacheprovider",
            "-q",
            "--tb=short",
            *map(str, files),
        ],
        plugins=[watch],
    )
    record = dict(
        files={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
        counts=Counter(r[2] for r in watch.rows),
        digest=hashlib.sha256(json.dumps(watch.rows).encode()).hexdigest(),
        warnings=watch.warnings,
        calls={"|".join(k): v for k, v in watch.dispatch.items()},
    )
    assert ("rastropy" in sys.modules) == watch.active
    assert watch.active or not watch.dispatch
    Path(sys.argv[2]).write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    raise SystemExit(status)


if __name__ == "__main__":
    main()
