"""Verify interruption history, original observations and cycle resampling."""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from benchmarks import photon_confirmation as trial  # noqa: E402

PREFIXES = {
    56: "5e3faf92f9a9ae5f72de2690ff41d442a5bda40b1b9a0027ddca308b23c34ddb",
    61: "c2dd6baddf5835731231ed92d9e004efe5a75123ff2f8bcc808a4d830f1a6556",
}


def rejected(rows):
    trial.validate(rows, complete=False)
    try:
        trial.validate(rows)
    except ValueError as error:
        trial.require(str(error) == "schedule", str(error))
    else:
        raise ValueError("accepted an incomplete journal")


def main():
    first = list(map(json.loads, (HERE / "raw/interrupted.jsonl").read_bytes().splitlines()))
    trial.require(len(first) == 12, "initial length")
    rejected(first)
    lines = (HERE / "raw/confirmation.jsonl").read_bytes().splitlines(keepends=True)
    rows = list(map(json.loads, lines))
    trial.require(len(rows) == 218, "schedule length")
    for n, digest in PREFIXES.items():
        trial.require(hashlib.sha256(b"".join(lines[:n])).hexdigest() == digest, "prefix changed")
        rejected(rows[:n])
    for a, b in zip(first, rows[:12], strict=True):
        for key in (
            "build",
            "file",
            "runtime",
            "runner",
            "job",
            "output",
            "dispatch",
            "start",
            "rows",
        ):
            trial.require(a[key] == b[key], f"invocations differ on {key}")

    summary = json.loads((HERE / "confirmation.json").read_text())
    trial.require(trial.audit(rows) == summary, "regenerate summary")
    trial.require(not summary["qualifies"], "interrupted trial cannot qualify")
    # Recompute percentiles using an independent indexing scheme, with
    # a single stream of cycle draws and separate arrays for the arms.
    draw = np.random.default_rng(20261214).integers(0, 12, (65536, 12))
    indices = (draw[:, :, None] * 6 + np.arange(6)).reshape(65536, 72)
    medians = []
    for role in "ABC":
        ns = np.array([r["ns"] for r in rows[2:] if r["job"][1] == role])
        medians.append(np.median(ns[indices], axis=1))
    a, b, c = medians
    for ratio, key in ((a / b, "control_ci"), (a / c, "ratio_ci")):
        np.testing.assert_array_equal(np.percentile(ratio, [2.5, 97.5]), summary[key])
    print("12 initial observations, 2 saved prefixes and 72 diagnostic rounds checked.")


if __name__ == "__main__":
    main()
