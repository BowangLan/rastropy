"""Verify an installed preview, exercise both score kernels and seal the local evidence."""

import argparse
import json
import os
import subprocess
import sys
import warnings
from pathlib import Path

from astropy.timeseries.periodograms.bls import _impl

import rastropy
from docs.benchmarks.bls_screen import stress as likelihood
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.snr_screen import stress as snr
from docs.benchmarks.weighted_bls import stress as weighted
from rastropy import _native

GRIDS = 8192


def doctor(disabled):
    env = os.environ.copy()
    env.pop("RASTROPY_DISABLE_ACCELERATION", None)
    if disabled:
        env["RASTROPY_DISABLE_ACCELERATION"] = "1"
    outcome = subprocess.run(
        [sys.executable, "-IB", "-m", "rastropy", "doctor", "--probe", "--json"],
        capture_output=True,
        timeout=90,
        env=env,
    )
    require(not outcome.stderr, "unexpected doctor diagnostic")
    require(outcome.returncode == (3 if disabled else 0), "probe exit code")
    report = json.loads(outcome.stdout)
    rows = report["probes"]
    require(len(rows) == 5 and all(r["matched"] and r["restored"] for r in rows), "probe results")
    expected = (
        ["inactive"] * 2 + ["astropy"] * 3
        if disabled
        else ["rust", "astropy", "rust", "rust", "astropy"]
    )
    require([r["backend"] for r in rows] == expected, "probe routes")
    require(all(r["status"] == ("unavailable" if disabled else "passed") for r in rows), "status")
    require(report["native_sha256"] == sha(Path(_native.__file__)), "native identity")
    return report


def record(wheel):
    for module in (rastropy, _native, _impl):
        require(
            Path(module.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()),
            "expected installed packages",
        )
    enabled = doctor(False)
    disabled = doctor(True)
    for key in ("platform", "edition", "timeseries_reference", "native_sha256", "versions"):
        require(enabled[key] == disabled[key], "same installation")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        first = likelihood.stress(GRIDS)
        second = snr.stress(GRIDS)
        require(first == second, "unit grid eligibility")
        errors = weighted.stress(GRIDS)
    for item in (first, errors):
        require(
            item["trials"] == 172808 and item["no_fit"] >= item["delegated"] > 0, "complete corpus"
        )
    return dict(
        filename=wheel.name,
        wheel_sha256=sha(wheel),
        reference_sha256=sha(Path(_impl.__file__)),
        build=_native.build_info(),
        enabled=enabled,
        disabled=disabled,
        unweighted=dict(objectives=2, **first),
        weighted=errors,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = record(args.wheel)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=True, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")
    print(f"PREVIEW_ROUTES_SHA256 {sha(args.output)}")
    for kind in ("unweighted", "weighted"):
        print(kind, data[kind])
