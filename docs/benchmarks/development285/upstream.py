"""Offline public test replay using installed, unchanged sources in fresh processes."""

import hashlib
import json
import random
import sys
from contextlib import nullcontext
from pathlib import Path

import astropy
import hypothesis
import numpy as np
import pytest
import reproject
from astropy.utils.data import conf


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
        warning = warning_message
        self.notices.append(
            (
                nodeid.split("/")[-1],
                when,
                warning.category.__module__,
                warning.category.__name__,
                str(warning.message),
            )
        )


def sha(b):
    return hashlib.sha256(b).hexdigest()


def run(arm, filename):
    files = {}
    checks = {}
    for package, modules in (
        (
            astropy,
            (
                "wcs/tests/test_utils",
                "wcs/wcsapi/tests/test_fitswcs",
                "wcs/wcsapi/tests/test_high_level_api",
            ),
        ),
        (
            reproject,
            (
                "interpolation/tests/test_core",
                "mosaicking/tests/test_coadd",
                "mosaicking/tests/test_wcs_helpers",
            ),
        ),
    ):
        for name in modules:
            path = Path(package.__file__).parent / (name + ".py")
            files[str(path)] = path
            checks[f"{package.__name__}/{name}.py"] = sha(path.read_bytes())
    if arm == "scoped":
        import rastropy

        ctx = rastropy.reuse_pixel_mappings(reproject=True)
    elif arm == "stock":
        ctx = nullcontext()
    else:
        raise ValueError(arm)
    random.seed(2852026)
    np.random.seed(2852026)
    obs = Outcome()
    with ctx as scope, conf.set_temp("allow_internet", False):
        code = pytest.main(
            [
                "--hypothesis-seed=2852026",
                "-p",
                "no:cacheprovider",
                "-q",
                "--tb=short",
                "-m",
                "not remote_data and not array_compare",
                *files,
            ],
            plugins=[obs],
        )
    record = dict(
        files=checks,
        versions={p.__name__: p.__version__ for p in (astropy, np, reproject, pytest, hypothesis)},
        cases=len(obs.cases),
        outcomes=sha(json.dumps(obs.cases).encode()),
        notices=len(obs.notices),
        warnings=sha(json.dumps(obs.notices).encode()),
        counts={s: sum(r[2] == s for r in obs.cases) for s in ("passed", "failed", "skipped")},
        exit_code=int(code),
    )
    if scope is not None:
        record["scope"] = {
            k: getattr(scope, k)
            for k in ("hits", "stores", "misses", "fallbacks", "restored", "retained_bytes")
        }
    elif "rastropy" in sys.modules:
        raise RuntimeError("stock imported Rastropy")
    filename.write_text(json.dumps(record, sort_keys=True, indent=2) + "\n")
    raise SystemExit(code)


if __name__ == "__main__":
    run(sys.argv[1], Path(sys.argv[2]))
