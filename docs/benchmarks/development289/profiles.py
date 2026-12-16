"""Replay the observed grids under both lenstronomy spellings without timing."""

import hashlib
import json
import sys
import warnings
from contextlib import ExitStack
from importlib.metadata import version
from pathlib import Path

import numpy as np
from lenstronomy.Cosmo.kde_likelihood import KDELikelihood
from study import CASES, ROOT, require, sha

SOURCE = ROOT / "examples/lens_posterior.py"
DIGEST = "b09c2455340e905d71fdc7a5573f147c4a66acca26ce09ee0ba6f39212ac4527"


def exercise(folder, arm):
    require(arm in ("stock", "current") and "rastropy" not in sys.modules, "imports")
    versions = [version(k) for k in ("astropy", "lenstronomy", "numpy", "scipy")]
    require(sha(SOURCE) == DIGEST, "example")
    code = SOURCE.read_text()
    name = "logLikelihood"
    if versions[1] == "1.14.1":
        # Adapt the caller to the installed API without touching either dependency.
        require(code.count("likelihood.logLikelihood(") == 1, "expected one call")
        name = "log_likelihood"
        code = code.replace("likelihood.logLikelihood(", "likelihood.log_likelihood(")
    ns = {"__name__": "lens_scan"}
    exec(compile(code, str(SOURCE), "exec"), ns)
    original = getattr(KDELikelihood, name)
    result = {}
    binary = None
    for task, (lens, file, checksum, n) in CASES.items():
        if task == "notebook":
            continue
        path = folder / file
        require(sha(path) == checksum, "chain")
        calls = {}
        with warnings.catch_warnings(record=True) as seen, ExitStack() as stack:
            warnings.simplefilter("always")
            if arm == "current":
                import rastropy as rt
                from rastropy import _native

                require(_native.build_info()["profile"] == "release", "release build")
                binary = sha(Path(_native.__file__))
                calls = stack.enter_context(rt.capture_dispatch())
                stack.enter_context(rt.accelerate_flat_models())
                stack.enter_context(rt.accelerate_hubble_scales())
                stack.enter_context(rt.accelerate_lensing_kde())
            dd, ddt = ns["load"](lens, path)
            grid = ns["scan"](lens, dd, ddt)
        require(getattr(KDELikelihood, name) is original, "leaked binding")
        require(not seen and dd.shape == ddt.shape == (n,) and sha(path) == checksum, "inputs")
        require(
            grid.shape == (32, 4) and grid.dtype.str == "<f8" and np.isfinite(grid).all(), "grid"
        )
        operation = "lenstronomy.KDELikelihood." + name
        if arm == "current":
            require(calls[(operation, "rust", "prepare")] == 1, "preparations")
            require(calls[(operation, "rust", "reuse")] == 31, "native reuse")
        result[task] = dict(
            method=name,
            calls={":".join(k): v for k, v in calls.items()},
            grid=hashlib.sha256(grid.tobytes()).hexdigest(),
            values=grid.tolist(),
        )
    require(("rastropy" in sys.modules) == (arm == "current"), "wrong arm")
    return dict(versions=versions, binary=binary, tasks=result)


def compare(folder):
    records = []
    for api in ("1.14.0", "1.14.1"):
        for numerical in ("old", "new"):
            prefix = folder / f"{api}-{numerical}"
            a, b = [
                json.loads(Path(f"{prefix}-{k}.json").read_bytes()) for k in ("stock", "current")
            ]
            require(a["versions"] == b["versions"] and a["binary"] is None, "runtime")
            obs = {}
            for task, row in b["tasks"].items():
                require({**row, "calls": {}} == a["tasks"][task], "paired output")
                obs[task] = {k: v for k, v in row.items() if k != "values"}
            records.append(dict(versions=b["versions"], binary=b["binary"], observations=obs))
    return records


if __name__ == "__main__":
    directory = Path(sys.argv[1])
    data = compare(directory) if len(sys.argv) == 2 else exercise(directory, sys.argv[2])
    print(json.dumps(data, indent=2, sort_keys=True, allow_nan=False))
