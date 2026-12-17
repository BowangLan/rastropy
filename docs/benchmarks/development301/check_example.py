"""Exercise a stock script and the CLI on either a local fixture or the exact M67 plate."""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from astropy.io import fits
from astropy.table import Table
from study import M67

from docs.benchmarks.development275.schedule import ROOT, require, sha

SCRIPT = ROOT / "examples/m67_artificial_stars.py"


def execute(folder, plate, count, arm, method):
    out = folder / f"{arm}-{method}.ecsv"
    env = os.environ.copy()
    env.pop("RASTROPY_DISABLE_ACCELERATION", None)
    if arm == "disabled":
        env["RASTROPY_DISABLE_ACCELERATION"] = "1"
    args = [sys.executable, "-Bs"]
    if arm != "stock":
        args.extend(["-m", "rastropy", "--scope", "gaussian-integration", "--audit"])
    args.extend([SCRIPT, plate, "--count", str(count), "--output", out, "--method", method])
    proc = subprocess.run(args, env=env, check=True, capture_output=True)
    if arm == "stock":
        require(not proc.stderr, "unexpected warning")
    else:
        calls = []
        if arm == "current" and method == "integrate":
            calls.append(
                dict(
                    operation="convolution.discretize_integrate_2D",
                    backend="rust",
                    reason="first panel",
                    calls=count,
                )
            )
        require(json.loads(proc.stderr) == dict(rastropy_dispatch=calls), "audit or warning")
    catalog = Table.read(out, format="ascii.ecsv")
    require(len(catalog) == count and not catalog["flags"].any(), "table output")
    require(np.array_equal(catalog["increment"], catalog["after"] - catalog["before"]), "flux")
    return proc.stdout, out.read_bytes()


def check(folder, path):
    if path is None:
        count = 1
        path = folder / "fixture.fits"
        fits.writeto(path, np.arange(1059**2, dtype=np.int32).reshape((1059, 1059)) % 1024)
    else:
        count = 4
        require(sha(path) == M67, "M67 plate")
    original = sha(path)
    for method in ("integrate", "center", "oversample"):
        reference = execute(folder, path, count, "stock", method)
        require(reference == execute(folder, path, count, "current", method), method)
        if method == "integrate":
            require(reference == execute(folder, path, count, "disabled", method), "disabled")
        print("Matched standard output and ECSV", count, method, flush=True)
    require(sha(path) == original, "input changed")


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        check(Path(directory), Path(sys.argv[1]) if len(sys.argv) > 1 else None)
