"""Compare installed Astropy cosmology tests in fresh interpreters."""

import json
import os
import subprocess
import sys
import tempfile
from collections import Counter
from contextlib import ExitStack
from pathlib import Path

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development277.upstream import Outcomes, fingerprint

SUITES = (
    "test_core.py",
    "test_parameters.py",
    "test_units.py",
    "test_realizations.py",
    "flrw/test_base.py",
    "flrw/test_flrw.py",
    "flrw/test_lambdacdm.py",
    "flrw/test_parameters.py",
    "funcs/test_comparison.py",
    "funcs/test_funcs.py",
    "test_utils.py",
    "flrw/test_w.py",
)


def bindings():
    from astropy.cosmology import LambdaCDM as C
    from astropy.cosmology._src.core import _COSMOLOGY_CLASSES

    return (
        C._integral_lookback_time,
        C.absorption_distance,
        C._integral_comoving_distance_z1z2_scalar,
        dict(_COSMOLOGY_CLASSES),
    )


def worker(role, path, mode):
    import astropy
    import pytest
    from astropy.utils import data, iers

    data.conf.allow_internet = False
    iers.conf.auto_download = False
    root = Path(astropy.__file__).parent / "cosmology/_src/tests"
    paths = [root / name for name in SUITES]
    files = {str(p.relative_to(root)): sha(p) for p in paths}
    plugin = Outcomes()
    original = bindings()
    with ExitStack() as stack:
        calls = {}
        if role == "new":
            import rastropy

            calls = stack.enter_context(rastropy.capture_dispatch())
            stack.enter_context(rastropy.accelerate_curved_distances())
            require(
                all(a is not b for a, b in zip(original[:-1], bindings()[:-1], strict=True)),
                "integral bindings",
            )
        if mode == "warm":
            import numpy as np
            from astropy.cosmology import LambdaCDM

            LambdaCDM(70.0, 0.3, 0.65, Tcmb0=2.7255).lookback_time(np.linspace(0.0, 6.0, 70))
            calls.clear()
        result = pytest.main(
            [
                "-q",
                "-p",
                "no:cacheprovider",
                "--tb=short",
                "-c",
                "/dev/null",
                "-m",
                "not remote_data",
                f"--confcutdir={root}",
                *map(str, paths),
            ],
            plugins=[plugin],
        )
    require(("rastropy" in sys.modules) == (role == "new"), "reference isolation")
    final = bindings()
    require(final[:-1] == original[:-1], "method restoration")
    # The upstream tests define classes. Compare their registration effects
    # to stock, including the order and identity of surviving entries.
    registry = [
        [
            (key, cls.__module__, cls.__qualname__, original[-1].get(key) is cls)
            for key, cls in snapshot[-1].items()
        ]
        for snapshot in (original, final)
    ]
    require(files == {str(p.relative_to(root)): sha(p) for p in paths}, "changed suites")
    require(result == pytest.ExitCode.OK, "upstream pytest failed")
    report = dict(
        astropy=astropy.__version__,
        files=files,
        registry=registry,
        cases=plugin.results,
        deselected=plugin.deselected,
        warnings=plugin.warnings,
        calls=sorted([*key, n] for key, n in calls.items()),
    )
    Path(path).write_text(json.dumps(report, sort_keys=True))


def compare(folder):
    old, new = [json.loads((folder / f"{tag}.json").read_bytes()) for tag in ("old", "new")]
    calls = new.pop("calls")
    require(old.pop("calls") == [], "missing scoped calls")
    require(old == new and old["astropy"] == "7.2.4", "upstream observations changed")
    totals = Counter()
    for phases in old["cases"].values():
        if any(phase[1] == "skipped" for phase in phases):
            totals["skipped_or_xfailed"] += 1
        else:
            require([p[0] for p in phases] == ["setup", "call", "teardown"], "test phase")
            require(all(p[1] == "passed" for p in phases), "upstream outcome")
            totals["passed"] += 1
    require(len(old["cases"]) >= 1375 and all(n > 0 for *_, n in calls), "unexpected selection")
    return dict(
        calls=calls,
        suites=len(old["files"]),
        cases=len(old["cases"]),
        totals=totals,
        deselected=len(old["deselected"]),
        warnings=len(old["warnings"]),
        registry_sizes=[len(x) for x in old["registry"]],
        fingerprint=fingerprint(old),
    )


if __name__ == "__main__":
    if len(sys.argv) == 4:
        worker(*sys.argv[1:])
    else:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(sys.argv[1] if len(sys.argv) == 2 else temp)
            reports = {}
            for mode in ("cold", "warm"):
                folder = root / mode
                folder.mkdir(exist_ok=True, parents=True)
                for tag in ("old", "new"):
                    subprocess.run(
                        [sys.executable, "-B", __file__, tag, str(folder / f"{tag}.json"), mode],
                        env=dict(
                            os.environ, PYTHONHASHSEED="0", PYTEST_DISABLE_PLUGIN_AUTOLOAD="1"
                        ),
                        check=True,
                    )
                reports[mode] = compare(folder)
            print(json.dumps(reports, sort_keys=True))
