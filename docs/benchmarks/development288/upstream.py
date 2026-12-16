"""Compare the installed Astropy FITS tests in fresh interpreters."""

import argparse
import hashlib
import json
import sys
from collections import Counter
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
import pytest
from astropy.io.fits import fitsrec


class Observations:
    def __init__(self):
        self.tests = []
        self.warnings = []

    def pytest_warning_recorded(self, warning_message, when, nodeid, location):
        msg = warning_message
        self.warnings.append([nodeid, when, msg.category.__name__, str(msg.message)])

    def pytest_runtest_logreport(self, report):
        if report.when == "call" or report.outcome != "passed":
            self.tests.append(
                [report.nodeid, report.when, report.outcome, hasattr(report, "wasxfail")]
            )


def run(mode, dest, heap_only):
    root = Path(astropy.__file__).parent / "io/fits/tests"
    files = [
        root / f"test_{name}.py"
        for name in (
            "table",
            "connect",
            "checksum",
            "hdulist",
            "uint",
            "structured",
            "groups",
            "diff",
        )
    ]
    obs = Observations()
    state = fitsrec._unwrapx, fitsrec._wrapx
    if mode == "scoped":
        import rastropy

        audit, scope = rastropy.capture_dispatch(), rastropy.accelerate_fits_bits()
    elif mode == "stock":
        audit, scope = nullcontext(), nullcontext()
    else:
        raise ValueError("unknown mode")
    np.random.seed(288)
    with audit as counts, scope:
        status = pytest.main(
            [
                "-q",
                "-m",
                "hugemem" if heap_only else "not hugemem",
                "--tb=short",
                "-p",
                "no:cacheprovider",
                f"--rootdir={root}",
                *map(str, files),
            ],
            plugins=[obs],
        )
    if state != (fitsrec._unwrapx, fitsrec._wrapx) or (
        mode == "stock" and "rastropy" in sys.modules
    ):
        raise RuntimeError("unexpected binding or import")
    result = dict(
        packages={m.__name__: m.__version__ for m in (astropy, np, pytest)},
        modules={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
        counts=dict(Counter(row[2] for row in obs.tests)),
        outcomes=hashlib.sha256(json.dumps(obs.tests).encode()).hexdigest(),
        warnings=obs.warnings,
        dispatch=[] if counts is None else [list(k) + [v] for k, v in sorted(counts.items())],
        status=int(status),
    )
    with dest.open("x") as fp:
        fp.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
    if heap_only and (result["counts"] != {"passed": 2} or result["dispatch"]):
        raise RuntimeError("expected both variable-length heap tests with no bit dispatch")
    raise SystemExit(status)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("stock", "scoped"))
    parser.add_argument("dest", type=Path)
    parser.add_argument("--heap-only", action="store_true", help="Only run the two multi-GiB tests")
    args = parser.parse_args()
    run(args.mode, args.dest, args.heap_only)
