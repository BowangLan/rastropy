"""Compare Astropy coordinates and Photutils sky polygon tests in fresh interpreters."""

import json
import os
import subprocess
import sys
import tempfile
from collections import Counter
from contextlib import ExitStack
from pathlib import Path

from run import require, sha

from docs.benchmarks.development277.upstream import Outcomes, fingerprint

SUITES = (
    "skyoffset_transformations",
    "frames",
    "matching",
    "sky_coord",
    "separation",
    "angles",
    "transformations",
    "representation_methods",
)


def bindings():
    from astropy.coordinates import (
        Angle,
        CartesianRepresentation,
        SkyCoord,
        SphericalRepresentation,
        UnitSphericalRepresentation,
    )

    return (
        SkyCoord.spherical_offsets_to,
        Angle._wrap_at,
        *(vars(CartesianRepresentation)[k] for k in ("norm", "transform", "dot", "cross")),
        *(
            vars(c)[k]
            for c in (SphericalRepresentation, UnitSphericalRepresentation)
            for k in ("to_cartesian", "from_cartesian")
        ),
    )


def worker(role, path):
    import astropy
    import photutils
    import pytest
    from astropy.utils import data, iers

    data.conf.allow_internet = False
    iers.conf.auto_download = False
    root = Path(astropy.__file__).parent / "coordinates/tests"
    paths = [root / f"test_{name}.py" for name in SUITES]
    paths += [Path(photutils.__file__).parent / "aperture/tests/test_polygon.py"]
    files = {p.name: sha(p) for p in paths}
    plugin = Outcomes()
    original = bindings()
    with ExitStack() as stack:
        calls = {}
        if role == "new":
            import rastropy

            calls = stack.enter_context(rastropy.capture_dispatch())
            stack.enter_context(rastropy.accelerate_geometry(workers=2))
        result = pytest.main(
            [
                "-q",
                "-p",
                "no:cacheprovider",
                "--tb=short",
                "-m",
                "not remote_data",
                f"--confcutdir={root}",
                *map(str, paths),
            ],
            plugins=[plugin],
        )
    require(("rastropy" in sys.modules) == (role == "new"), "reference isolation")
    require(bindings() == original, "scope restoration")
    require(files == {p.name: sha(p) for p in paths}, "changed suites")
    require(result == pytest.ExitCode.OK, "upstream pytest failed")
    report = dict(
        astropy=astropy.__version__,
        photutils=photutils.__version__,
        files=files,
        cases=plugin.results,
        deselected=plugin.deselected,
        warnings=plugin.warnings,
        calls=sorted([*key, n] for key, n in calls.items()),
    )
    Path(path).write_text(json.dumps(report, sort_keys=True))


def compare(folder):
    old, new = [json.loads((folder / f"{tag}.json").read_bytes()) for tag in ("old", "new")]
    calls = new.pop("calls")
    require(old.pop("calls") == [] and calls, "missing scoped calls")
    require(old == new and old["astropy"] == "7.2.4", "upstream observations changed")

    # Compare complete node IDs before dropping machine-specific prefixes
    # for the portable fingerprint. The nine filenames are distinct.
    def name(node):
        return node.split("site-packages/")[-1]

    portable = {name(k): v for k, v in old["cases"].items()}
    require(len(portable) == len(old["cases"]), "ambiguous test IDs")
    old["cases"] = portable
    old["deselected"] = [name(k) for k in old["deselected"]]
    old["warnings"] = [[name(k), *row] for k, *row in old["warnings"]]
    totals = Counter()
    for phases in old["cases"].values():
        if any(phase[1] == "skipped" for phase in phases):
            totals["skipped_or_xfailed"] += 1
        else:
            require([p[0] for p in phases] == ["setup", "call", "teardown"], "test phase")
            require(all(p[1] == "passed" for p in phases), "upstream outcome")
            totals["passed"] += 1
    require(
        old["photutils"] == "3.1.1"
        and totals["passed"] >= 1137
        and len(old["files"]) == 9
        and any(
            k[0] == "coordinates.SkyCoord.spherical_offsets_to" and k[1] == "rust" for k in calls
        ),
        "offset coverage",
    )
    return dict(
        suites=len(old["files"]),
        files=old["files"],
        cases=len(old["cases"]),
        totals=totals,
        excluded=old["deselected"],
        skipped=[k for k, phases in old["cases"].items() if any(p[1] == "skipped" for p in phases)],
        deselected=len(old["deselected"]),
        warnings=len(old["warnings"]),
        calls=calls,
        fingerprint=fingerprint(old),
    )


if __name__ == "__main__":
    if len(sys.argv) == 3:
        worker(*sys.argv[1:])
    else:
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(sys.argv[1] if len(sys.argv) == 2 else temp)
            folder.mkdir(exist_ok=True)
            for tag in ("old", "new"):
                subprocess.run(
                    [sys.executable, "-B", __file__, tag, str(folder / f"{tag}.json")],
                    env=dict(os.environ, PYTHONHASHSEED="0", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"),
                    check=True,
                )
            print(json.dumps(compare(folder), sort_keys=True))
