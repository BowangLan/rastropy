"""Execute installed geodetic and observing tests in separate interpreters."""

import json
import os
import sys
from contextlib import contextmanager, nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory

import astropy
import pytest
from astropy.config import set_temp_cache
from astropy.utils import data, iers

import rastropy
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development304.upstream import Outcomes

SELECTION = (
    "coordinates/tests/test_earth.py",
    "coordinates/tests/test_sites.py",
    "coordinates/tests/test_geodetic_representations.py",
    "coordinates/tests/test_intermediate_transformations.py",
    "coordinates/tests/test_icrs_observed_transformations.py",
    "time/tests/test_precision.py",
    "time/tests/test_ut1.py",
)
SITES = "46ce77425951e9faddf935a2ad83b6f4da57f318d4674f70adaf78da023e1d60"


@contextmanager
def cache(name):
    # Some Astroplan tests call EarthLocation.of_site without a remote-data
    # marker. Use a fresh local download cache for each process.
    with TemporaryDirectory() as path, set_temp_cache(path):
        if name == "astroplan":
            filename = Path(os.environ["ASTROPY_SITES"])
            require(sha(filename) == SITES, "observatory registry")
            data.import_file_to_cache(data.conf.dataurl + "coordinates/sites.json", str(filename))
        yield


def suite(name):
    if name == "astropy":
        root = Path(astropy.__file__).parent
        return root, [root / path for path in SELECTION]
    if name == "astroplan":
        import astroplan

        require(astroplan.__version__ == "0.10.1", "astroplan version")
        root = Path(astroplan.__file__).parent
        return root, [root / "tests/test_observer.py"]
    raise ValueError("unknown suite")


def main(name, arm, output):
    require(arm in ("stock", "scope") and __debug__, "arm or assertions")
    data.conf.allow_internet = iers.conf.auto_download = False
    root, files = suite(name)
    observed = Outcomes()
    with (
        cache(name),
        rastropy.capture_dispatch() as calls,
        rastropy.accelerate_geodetic() if arm == "scope" else nullcontext(),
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
                *map(str, files),
            ],
            plugins=[observed],
        )
    print(calls)
    require(observed.state and (arm == "scope" or not calls), "outcomes or baseline isolation")
    if arm == "scope":
        require(
            calls["coordinates.EarthLocation.from_geodetic", "rust", "ellipsoid"] > 0,
            "no native dispatch",
        )
    output.write_text(json.dumps(sorted(observed.state)) + "\n")
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2], Path(sys.argv[3])))
