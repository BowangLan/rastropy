"""Exercise Astropy table and Photutils PSF tests with both hstack paths."""

import json
import sys
from contextlib import nullcontext
from pathlib import Path

import astropy
import pytest
from astropy.utils import data, iers

import rastropy
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development304.upstream import Outcomes

PACKAGES = {
    "table": (astropy, ("operations", "column", "mixin", "table", "init_table")),
    "psf": (None, ("components", "photometry", "iterative")),
}


def main(suite, arm, output):
    require(arm in ("stock", "scope") and __debug__, "arm or assertions")
    package, names = PACKAGES[suite]
    if package is None:
        import photutils as package

        require(package.__version__ == "3.1.1", "Photutils")
    data.conf.allow_internet = iers.conf.auto_download = False
    root = Path(package.__file__).parent
    tests = root / suite / "tests"
    record = Outcomes()
    with (
        rastropy.capture_dispatch() as calls,
        rastropy.accelerate_hstack() if arm == "scope" else nullcontext(),
    ):
        status = pytest.main(
            [
                "-q",
                "-c",
                "/dev/null",
                "--confcutdir",
                str(root.parent),
                "-p",
                "no:cacheprovider",
                "-m",
                "not remote_data",
                "--disable-warnings",
                "--tb=short",
                *(str(tests / f"test_{name}.py") for name in names),
            ],
            plugins=[record],
        )
    print(calls)
    require(record.state and (arm != "stock" or not calls), "test or routing")
    output.write_text(json.dumps(sorted(record.state)) + "\n")
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2], Path(sys.argv[3])))
