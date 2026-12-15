"""A changed physical result or defective route must invalidate the timing."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "docs" / "benchmarks" / "development264"


def verify(profile, path):
    return subprocess.run(
        [sys.executable, "-B", "-S", str(ROOT / profile / "compare.py"), str(path)],
        text=True,
        capture_output=True,
        check=False,
    )


@pytest.mark.parametrize("profile", ["radio", "lensing"])
def test_stored_workflow_observations(profile):
    run = verify(profile, ROOT / "raw")
    assert run.returncode == 0, run.stderr
    summary = json.loads(run.stdout)
    if profile == "lensing":
        assert summary["qualified_100x_vote"] is False
        assert len(summary["total_speed_ratios"]) == 2
    else:
        assert summary["hi"]["observations_matched"] == 16
        assert summary["hi_hhli"]["observations_matched"] == 16


@pytest.mark.parametrize(
    "profile,name,keys,replacement,reason",
    [
        (
            "radio",
            "radio-scoped-b",
            ("runs", 6, "observed", "_", "c_order"),
            "0" * 64,
            "observable mismatch",
        ),
        ("radio", "radio-stock-a", ("runs", 0, "observed", "closed"), False, "HI FITS leak"),
        ("radio", "radio-scoped-a", ("runs", 4, "dispatch"), [], "missing Quantity.stack"),
        ("radio", "radio-stock-b", ("runs", 5, "observed", "warnings"), [], "observable mismatch"),
        ("lensing", "stock-b", ("observed", "chain", "sha256_c"), "f" * 64, "observable mismatch"),
        ("lensing", "reuse-original", ("observed", "failure", 1), "other error", "error"),
        ("lensing", "reuse-b", ("dispatch", "restored"), False, "restore"),
        ("lensing", "reuse-a", ("observed", "rng", 2), -1, "observable mismatch"),
        ("lensing", "reuse-b", ("ns", "total"), 10000, "timer"),
    ],
)
def test_mismatched_evidence_is_rejected(tmp_path, profile, name, keys, replacement, reason):
    reports = tmp_path / "raw"
    shutil.copytree(ROOT / "raw", reports)
    file = reports / f"{name}.json"
    data = json.loads(file.read_bytes())
    target = data
    for key in keys[:-1]:
        target = target[key]
    target[keys[-1]] = replacement
    file.write_text(json.dumps(data))
    run = verify(profile, reports)
    assert run.returncode != 0
    assert reason in run.stderr, run.stderr
