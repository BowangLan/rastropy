"""Run stock Astropy's own tests with original imports, one fresh process per role."""

import hashlib
import json
import sys
from contextlib import nullcontext
from pathlib import Path

import astropy.time
import pytest
from astropy.utils import iers

SUITES = (
    "basic comparisons custom_formats delta fast_parser functions guess mask methods "
    "pickle precision quantity_interaction"
)
ROOT = Path(astropy.time.__file__).resolve().parent / "tests"


class Cases:
    def __init__(self):
        self.events = []

    def pytest_runtest_logreport(self, report):
        if report.when == "call" or not report.passed:
            node = (
                report.nodeid.split("/")[-1]
                if "::" not in report.nodeid
                else (
                    report.nodeid.split("::")[0].split("/")[-1]
                    + "::"
                    + report.nodeid.split("::", 1)[1]
                )
            )
            reason = getattr(report, "wasxfail", "")
            if report.skipped and not hasattr(report, "wasxfail"):
                reason = str(report.longrepr[-1])
            result = "xfail" if hasattr(report, "wasxfail") and report.skipped else report.outcome
            self.events.append((node, report.when, result, reason))


if __name__ == "__main__":
    role, output = sys.argv[1:]
    if role == "C":
        import rastropy as r

        scope = r.accelerate_time_strings()
    elif role == "A":
        scope = nullcontext()
    else:
        raise ValueError(role)
    iers.conf.auto_download = False
    cases = Cases()
    with scope:
        status = pytest.main(
            [
                "-q",
                "--tb=short",
                "-p",
                "no:cacheprovider",
                "--confcutdir",
                str(ROOT),
                "-m",
                "not remote_data",
                *(str(ROOT / f"test_{s}.py") for s in SUITES.split()),
            ],
            plugins=[cases],
        )
    counts = {
        s: sum(x[2] == s for x in cases.events) for s in ["passed", "skipped", "xfail", "failed"]
    }
    counts["sha256"] = hashlib.sha256(json.dumps(cases.events).encode()).hexdigest()
    counts["astropy"] = astropy.__version__
    Path(output).write_text(json.dumps(counts, indent=2) + "\n")
    raise SystemExit(status)
