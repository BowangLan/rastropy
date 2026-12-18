"""Record installed test identities and outcomes for two separate interpreters."""

import hashlib
import json
import sys
from contextlib import ExitStack
from pathlib import Path

import astropy
import ccdproc
import numpy as np
import pytest


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Cases:
    def __init__(self):
        self.rows = []
        self.warnings = []

    def pytest_warning_recorded(self, warning_message, when, nodeid, location):
        kind = warning_message.category
        self.warnings.append(
            [
                nodeid.split("/")[-1],
                when,
                kind.__module__,
                kind.__name__,
                str(warning_message.message),
            ]
        )

    def pytest_runtest_logreport(self, report):
        if report.when == "call" or report.outcome != "passed":
            # The prefix depends on the location of the virtual environment.
            name = report.nodeid.split("/")[-1]
            self.rows.append([name, report.when, report.outcome, hasattr(report, "wasxfail")])


def run(mode):
    paths = {}
    for parent, files in (
        (
            astropy,
            [
                "nddata/tests/test_nduncertainty",
                "nddata/tests/test_nddata",
                "nddata/tests/test_ccddata",
                "nddata/mixins/tests/test_ndarithmetic",
            ],
        ),
        (
            ccdproc,
            ["tests/test_ccdproc", "tests/test_cosmicray", "tests/test_wrapped_external_funcs"],
        ),
    ):
        for name in files:
            path = Path(parent.__file__).parent / (name + ".py")
            paths[path] = sha(path.read_bytes())
    observer = Cases()
    np.random.seed(20261210)
    result = dict(
        versions={p.__name__: p.__version__ for p in (astropy, ccdproc, np, pytest)},
        files={p.name: h for p, h in paths.items()},
    )
    with ExitStack() as stack:
        if mode == "scoped":
            import rastropy

            cp = stack.enter_context(rastropy.accelerate_ccdproc())
            ua = stack.enter_context(rastropy.accelerate_uncertainties(ccd_arithmetic=True))
        elif mode != "stock":
            raise ValueError(mode)
        status = pytest.main(
            ["-q", "-ra", "--tb=short", "-m", "not remote_data", *map(str, paths)],
            plugins=[observer],
        )
    if mode == "scoped":
        if not cp.restored or not ua.restored:
            raise RuntimeError("failed to restore a binding")
        result["dispatch"] = dict(
            median=cp.spatial_medians,
            errors=ua.accepted,
            fallback=ua.declined,
            arithmetic=ua.arithmetic,
            copies=ua.copies,
            propagated=ua.propagated,
        )
    elif "rastropy" in sys.modules:
        raise RuntimeError("stock imported Rastropy")
    result["outcome_sha256"] = sha(json.dumps(observer.rows, separators=(",", ":")).encode())
    result["counts"] = {
        s: sum(r[2] == s for r in observer.rows) for s in ("passed", "skipped", "failed")
    }
    result["exit_code"] = int(status)
    result["warnings"] = observer.warnings
    Path(sys.argv[2]).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    raise SystemExit(status)


if __name__ == "__main__":
    run(sys.argv[1])
