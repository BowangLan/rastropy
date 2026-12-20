"""Compare installed Astropy test phases under either scope or the reference."""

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

FILES = (
    "coordinates/tests/test_angles.py",
    "coordinates/tests/test_angle_generators.py",
    "coordinates/tests/test_sky_coord.py",
    "coordinates/tests/test_sky_coord_velocities.py",
    "coordinates/tests/test_representation.py",
    "table/tests/test_init_table.py",
    "table/tests/test_mixin.py",
)


def main(arm, output):
    scopes = dict(
        stock=nullcontext,
        angles=rastropy.accelerate_angle_lists,
        sky=rastropy.accelerate_coordinates,
    )
    require(arm in scopes and __debug__, "arm or assertions")
    root = Path(astropy.__file__).parent
    data.conf.allow_internet = iers.conf.auto_download = False
    record = Outcomes()
    with rastropy.capture_dispatch() as calls, scopes[arm]():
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
                *(str(root / name) for name in FILES),
            ],
            plugins=[record],
        )
    print(calls)
    require(record.state and (arm != "stock" or not calls), "test or routing")
    output.write_text(json.dumps(sorted(record.state)) + "\n")
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], Path(sys.argv[2])))
