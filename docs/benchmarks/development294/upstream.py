"""Exercise the installed Astropy FITS suites in independent Python processes."""

import argparse
import json
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
import pytest
from astropy.io.fits import ColDefs


class Capture:
    def __init__(self):
        self.outcomes = []
        self.warnings = []

    def pytest_warning_recorded(self, warning_message, when, nodeid, location):
        self.warnings.append(
            [nodeid, when, warning_message.category.__name__, str(warning_message.message)]
        )

    def pytest_runtest_logreport(self, report):
        if report.when == "call" or not report.passed:
            self.outcomes.append(
                [report.nodeid, report.when, report.outcome, hasattr(report, "wasxfail")]
            )


def run(mode, path):
    root = Path(astropy.__file__).parent / "io/fits/tests"
    modules = "table connect checksum hdulist uint structured groups diff"
    files = [str(root / f"test_{name}.py") for name in modules.split()]
    obs = Capture()
    initial = (ColDefs._init_from_table, ColDefs._init_from_array)
    scope = audit = nullcontext()
    if mode == "columns":
        import rastropy

        scope = rastropy.accelerate_fits_columns()
        audit = rastropy.capture_dispatch()
    np.random.seed(294)
    with audit as counts, scope:
        status = pytest.main(
            [
                "-q",
                "-m",
                "not hugemem",
                "--tb=short",
                "-p",
                "no:cacheprovider",
                f"--rootdir={root}",
                *files,
            ],
            plugins=[obs],
        )
    if initial != (ColDefs._init_from_table, ColDefs._init_from_array):
        raise RuntimeError("column scope leaked")
    if counts is not None:
        print(counts)
        if not (
            counts["fits.columns", "rust", "binary header"]
            and counts["fits.columns", "python", "numeric record"]
        ):
            raise AssertionError("missing dispatch")
    path.write_text(json.dumps(vars(obs), sort_keys=True))
    raise SystemExit(status)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["stock", "columns"])
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.mode, args.out)
