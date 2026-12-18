"""Run upstream cosmic-ray tests in one public scope or in a clean process."""

import sys
from contextlib import nullcontext
from pathlib import Path

import astroscrappy
import pytest
from run import require


def run(arm, package="astroscrappy"):
    require(arm in ("stock", "rust") and "rastropy" not in sys.modules, "choose stock or rust")
    if arm == "rust":
        import rastropy

        manager = rastropy.accelerate_ccdproc(fused_lacosmic=True)
    else:
        manager = nullcontext()
    require(package in ("astroscrappy", "ccdproc"), "choose astroscrappy or ccdproc")
    suite = Path(astroscrappy.__file__).parent / "tests"
    if package == "ccdproc":
        import ccdproc

        suite = Path(ccdproc.__file__).parent / "tests/test_cosmicray.py"
    with manager as scope:
        code = pytest.main(["-q", "-rxX", "--tb=short", str(suite)])
    if scope is not None:
        require(
            scope.restored and scope.separable_medians + scope.detectors > 0,
            "no native filters or restoration",
        )
        print(
            scope.detectors,
            "fused detectors,",
            scope.detector_iterations,
            "iterations,",
            scope.separable_medians,
            "native filters, detector restored",
        )
    else:
        require("rastropy" not in sys.modules, "stock isolation")
    return code


if __name__ == "__main__":
    raise SystemExit(run(*sys.argv[1:]))
