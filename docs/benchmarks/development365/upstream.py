"""Compare installed Astropy's direction, differential and velocity test outcomes."""

import json
import sys
from contextlib import nullcontext
from pathlib import Path

import astropy
import pytest
from astropy.coordinates import UnitSphericalRepresentation
from astropy.utils import data, iers

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development304.upstream import Outcomes

SUITES = (
    "representation",
    "unit_representation",
    "representation_arithmetic",
    "representation_methods",
    "sky_coord",
    "sky_coord_velocities",
    "frames_with_velocity",
    "finite_difference_velocities",
    "regression",
    "masked",
)


def run(arm, output):
    require(arm in ("stock", "scope") and __debug__, "arm or assertions")
    data.conf.allow_internet = iers.conf.auto_download = False
    root = Path(astropy.__file__).parent / "coordinates/tests"
    cls = UnitSphericalRepresentation
    original = cls.represent_as
    outcomes = Outcomes()
    with (
        rt.capture_dispatch() as counts,
        rt.accelerate_space_motion() if arm == "scope" else nullcontext(),
    ):
        require((cls.represent_as is not original) == (arm == "scope"), "scope activation")
        status = pytest.main(
            [
                "-q",
                "-c",
                "/dev/null",
                "--confcutdir",
                str(root),
                "-p",
                "no:cacheprovider",
                "-m",
                "not remote_data and not hugemem",
                "--disable-warnings",
                "--tb=short",
                *(str(root / f"test_{k}.py") for k in SUITES),
            ],
            plugins=[outcomes],
        )
    require(cls.represent_as is original, "method restoration")
    require(outcomes.state and (arm == "scope" or not counts), "coverage or original isolation")
    print(counts)
    output.write_text(json.dumps(sorted(outcomes.state)) + "\n")
    return status


if __name__ == "__main__":
    sys.exit(run(sys.argv[1], Path(sys.argv[2])))
