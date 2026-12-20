"""Run the installed Astropy visualization tests in isolated, seeded processes."""

import json
import random
import sys
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
import pytest
from astropy.utils import data, iers
from astropy.visualization import AsymmetricPercentileInterval, ZScaleInterval

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development304.upstream import Outcomes

SUITES = ("basic_rgb", "histogram", "interval", "lupton_rgb", "norm", "stretch")


def bindings():
    return ZScaleInterval.get_limits, AsymmetricPercentileInterval.get_limits


def run(arm, target):
    require(arm in ("stock", "scope") and __debug__, "mode")
    root = Path(astropy.__file__).parent / "visualization/tests"
    data.conf.allow_internet = iers.conf.auto_download = False
    random.seed(3752026)
    np.random.seed(3752026)
    original = bindings()
    results = Outcomes()
    with (
        rt.capture_dispatch() as hits,
        rt.accelerate_image_limits() if arm == "scope" else nullcontext(),
    ):
        require(
            all((a is b) == (arm == "stock") for a, b in zip(original, bindings(), strict=True)),
            "scope",
        )
        status = pytest.main(
            [
                "-q",
                "--disable-warnings",
                "--tb=short",
                "-c",
                "/dev/null",
                "--confcutdir",
                str(root),
                "-p",
                "no:cacheprovider",
                "-m",
                "not remote_data and not hugemem",
                *(str(root / f"test_{k}.py") for k in SUITES),
            ],
            plugins=[results],
        )
    require(bindings() == original, "restoration")
    require(results.state and (arm == "scope" or not hits), "outcomes")
    if arm == "scope":
        require(
            hits["visualization.ZScaleInterval.get_limits", "astropy", "reference"] > 0,
            "small examples",
        )
    print(hits)
    target.write_text(json.dumps(sorted(results.state)) + "\n")
    return status


if __name__ == "__main__":
    sys.exit(run(sys.argv[1], Path(sys.argv[2])))
