"""Run the installed lenstronomy interpolation tests with and without all four scopes."""

import json
import os
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development277.upstream import Outcomes, fingerprint

SOURCE = "ee3f7e285384ece83d39ca04ae6cf3c4c382711a3849a330897e7d15cb04b344"


def bindings():
    from astropy.cosmology import FLRW, FlatLambdaCDM
    from lenstronomy.Cosmo.cosmo_interp import CosmoInterp as Lens

    return (
        FLRW.h,
        FLRW.hubble_distance,
        FLRW.hubble_time,
        FlatLambdaCDM.__init__,
        Lens._interpolate_comoving_distance,
        Lens.angular_diameter_distance,
        Lens.angular_diameter_distance_z1z2,
    )


def worker(arm, target):
    import lenstronomy
    import numpy as np
    import pytest

    test = Path(lenstronomy.__file__).parents[1] / "test/test_Cosmo/test_cosmo_interp.py"
    require(sha(test) == SOURCE, "test source")
    plugin = Outcomes()
    before = bindings()
    np.random.seed(281)
    with ExitStack() as stack:
        calls = {}
        if arm == "current":
            import rastropy as rt

            calls = stack.enter_context(rt.capture_dispatch())
            for f in (
                rt.accelerate_flat_models,
                rt.accelerate_lensing,
                rt.accelerate_hubble_scales,
                rt.accelerate_lensing_distances,
            ):
                stack.enter_context(f())
        result = pytest.main(
            ["-q", "--tb=short", "-p", "no:cacheprovider", str(test)], plugins=[plugin]
        )
    require(sha(test) == SOURCE and before == bindings(), "source or restoration")
    require(
        result == pytest.ExitCode.OK and ("rastropy" in sys.modules) == (arm == "current"),
        "outcomes or isolation",
    )
    target.write_text(
        json.dumps(
            dict(
                tests=plugin.results,
                warnings=plugin.warnings,
                deselected=plugin.deselected,
                calls=sorted([*key, n] for key, n in calls.items()),
            )
        )
    )


def compare(root):
    records = []
    for arm in ("stock", "current"):
        target = root / f"{arm}.json"
        subprocess.run(
            [sys.executable, "-B", __file__, arm, str(target)],
            env=dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", PYTHONHASHSEED="0"),
            check=True,
        )
        records.append(json.loads(target.read_bytes()))
    old, new = records
    calls = new.pop("calls")
    require(
        old.pop("calls") == [] and old == new and len(old["tests"]) == 3 and not old["deselected"],
        "upstream equivalence",
    )
    for phases in old["tests"].values():
        require(
            [p[0] for p in phases] == ["setup", "call", "teardown"]
            and all(p[1] == "passed" for p in phases),
            "test did not run",
        )
    # All six single-redshift calls use lists or nonzero curvature.
    # Only the flat pair in test_angular_diameter_distance_z1z2 is eligible.
    lens = "lenstronomy.CosmoInterp."
    require(
        calls
        == [
            ["cosmology.FLRW.hubble_distance", "astropy", "first access", 1],
            ["cosmology.FLRW.hubble_distance", "rust", "", 8],
            ["cosmology.FlatLambdaCDM.__init__", "astropy", "reference", 3],
            [lens + "angular_diameter_distance", "astropy", "reference", 6],
            [lens + "angular_diameter_distance_z1z2", "astropy", "reference", 2],
            [lens + "angular_diameter_distance_z1z2", "rust", "", 1],
            [lens + "comoving_distance", "astropy", "outside flat distance domain", 6],
            [lens + "comoving_distance", "rust", "", 3],
        ],
        "unexpected interpolation coverage",
    )
    print(
        json.dumps(
            dict(
                calls=calls,
                tests=len(old["tests"]),
                warnings=old["warnings"],
                observations=fingerprint(old),
            ),
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    if len(sys.argv) > 1:
        worker(sys.argv[1], Path(sys.argv[2]))
    else:
        with tempfile.TemporaryDirectory() as folder:
            compare(Path(folder))
