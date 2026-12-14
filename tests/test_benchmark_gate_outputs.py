"""Saved gate values precede clocks and cannot turn validation into timing."""

import hashlib
import json
import subprocess
import sys
from argparse import Namespace

import astropy.units as u
import numpy as np
import pytest

from benchmarks import run
from benchmarks.workloads import Workload


def settings(**changes):
    values = dict(
        worker="units",
        tier="smoke",
        seed=196,
        repeats=1,
        warmups=0,
        image_fits=None,
        catalog_fits=None,
        memory_backend=None,
    )
    values.update(changes)
    return Namespace(**values)


def stub_worker(monkeypatch, workload):
    monkeypatch.setattr(run, "build", lambda *args: workload)
    monkeypatch.setattr(run, "_check_source", lambda *args: "source")
    monkeypatch.setattr(run, "_check_runtime", lambda *args: "runtime")
    monkeypatch.setattr(run, "_check_inputs", lambda *args: "inputs")


def load_receipt(receipt):
    from pathlib import Path

    path = Path(receipt["manifest_path"])
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == receipt["manifest_sha256"]
    return path.parent, json.loads(raw)


def test_gate_outputs_and_control_saved_before_any_clock(tmp_path, monkeypatch):
    values = np.arange(37, dtype=float) * u.Mpc
    workload = Workload(
        "units",
        lambda: values.copy(),
        lambda: values.copy(),
        37,
        controls={"independent": lambda: values.copy()},
    )
    stub_worker(monkeypatch, workload)
    destination = tmp_path / "outputs"
    timed = []

    def sample(call):
        assert (destination / "primary/manifest.json").is_file()
        assert (destination / "control-0000/manifest.json").is_file()
        timed.append(call())
        return 0.001

    monkeypatch.setattr(run, "_sample", sample)
    result = run.worker(settings(parity_artifacts_dir=destination))
    assert len(timed) == 4
    directory, manifest = load_receipt(result["parity_artifacts"]["primary"])
    assert list(manifest["outputs"]) == ["astropy", "rastropy"]
    for node in manifest["outputs"].values():
        assert node["unit"] == "Mpc" and node["shape"] == [37]
        blob = manifest["blobs"][node["blob"]]
        np.testing.assert_array_equal(
            np.load(directory / blob["path"], allow_pickle=False), values.value
        )
    assert manifest["metadata"]["source_sha256"] == "source"
    assert "parity not asserted" in manifest["metadata"]["phase"]
    assert manifest["metadata"]["warnings"] == {"astropy": [], "rastropy": []}


def test_failed_numeric_gate_keeps_both_outputs_and_never_times(tmp_path, monkeypatch):
    workload = Workload("units", lambda: np.array([1.0]), lambda: np.array([2.0]), 1)
    stub_worker(monkeypatch, workload)
    timed = []
    monkeypatch.setattr(run, "_sample", lambda call: timed.append(call))
    with pytest.raises(AssertionError):
        run.worker(settings(parity_artifacts_dir=tmp_path / "outputs"))
    manifest = json.loads((tmp_path / "outputs/primary/manifest.json").read_bytes())
    assert len(manifest["blobs"]) == 2 and timed == []


def test_gate_only_saves_values_but_runs_no_warmups_or_samples(tmp_path, monkeypatch):
    calls = []

    def reference():
        calls.append("reference")
        return np.arange(5.0)

    def candidate():
        calls.append("candidate")
        return np.arange(5.0)

    stub_worker(monkeypatch, Workload("units", reference, candidate, 5))
    monkeypatch.setattr(run, "_sample", lambda call: pytest.fail("unexpected timed call"))
    result = run.worker(
        settings(gate_only=True, warmups=12, repeats=19, parity_artifacts_dir=tmp_path / "gate")
    )
    assert calls == ["reference", "candidate"]
    assert result["status"] == "validated" and result["performance_measured"] is False
    assert not any(key in result for key in ["timings", "speedup", "performance_verdict"])
    load_receipt(result["parity_artifacts"]["primary"])


def test_parent_verifies_saved_manifest_and_every_blob(tmp_path, monkeypatch):
    stub_worker(monkeypatch, Workload("units", lambda: np.arange(4.0), lambda: np.arange(4.0), 4))
    result = run.worker(settings(gate_only=True, parity_artifacts_dir=tmp_path / "gate"))
    expected = Namespace(
        seed=196,
        expected_source_sha256="source",
        expected_runtime_sha256="runtime",
        expected_inputs_sha256="inputs",
    )
    run._check_gate_artifacts(result, tmp_path / "gate", expected)
    directory, manifest = load_receipt(result["parity_artifacts"]["primary"])
    blob = next(iter(manifest["blobs"].values()))
    path = directory / blob["path"]
    raw = bytearray(path.read_bytes())
    raw[-1] ^= 1
    path.write_bytes(raw)
    with pytest.raises(ValueError, match="numerical blob changed"):
        run._check_gate_artifacts(result, tmp_path / "gate", expected)


def test_worker_command_propagates_gate_mode_only_to_paired_artifacts(tmp_path):
    args = settings(gate_only=True)
    cmd = run._worker_cmd(args, "units", "smoke", parity_artifacts_dir=tmp_path / "gate")
    assert "--gate-only" in cmd and "--parity-artifacts-dir" in cmd
    memory = run._worker_cmd(
        args, "units", "smoke", "astropy", parity_artifacts_dir=tmp_path / "unused"
    )
    assert "--parity-artifacts-dir" not in memory


def test_missing_artifact_receipt_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="did not retain"):
        run._check_gate_artifacts({}, tmp_path, Namespace())


@pytest.mark.parametrize("mode", ["validation", "false_speed_claim", "missing_artifacts"])
def test_coordinator_separates_validated_outputs_from_performance(tmp_path, monkeypatch, mode):
    output = tmp_path / "result.json"
    options = ["benchmarks.run", "--cases", "units", "--tier", "smoke", "--output", str(output)]
    body = {"case": "units", "tier": "smoke", "status": "validated", "performance_measured": False}
    if mode != "missing_artifacts":
        options.append("--gate-only")
    else:
        options += ["--parity-artifacts-dir", str(tmp_path / "gate")]
        body["status"] = "passed"
    if mode == "false_speed_claim":
        body["speedup"] = 1000
    monkeypatch.setattr(sys, "argv", options)
    monkeypatch.setattr(
        run,
        "_metadata",
        lambda args: {
            "source_sha256": "source",
            "runtime_sha256": "runtime",
            "inputs_sha256": "inputs",
        },
    )
    monkeypatch.setattr(run, "_estimate", lambda *args: (160, False))
    monkeypatch.setattr(
        run.subprocess,
        "run",
        lambda cmd, **kwargs: subprocess.CompletedProcess(
            cmd, 0, stdout=json.dumps(body), stderr=""
        ),
    )
    if mode == "validation":
        run.main()
        result = json.loads(output.read_bytes())["results"][0]
        assert result["status"] == "validated" and "speedup" not in result
    else:
        with pytest.raises(SystemExit) as error:
            run.main()
        assert error.value.code == 1
        result = json.loads(output.read_bytes())["results"][0]
        assert result["status"] == "failed" and "speedup" not in result


@pytest.mark.parametrize(
    "corruption",
    [
        "case",
        "tier",
        "roles",
        "missing_reference",
        "blob_key",
        "seed",
        "fixture",
        "warnings",
        "array_class",
        "missing_shape",
        "reported_identity",
    ],
)
def test_parent_rejects_mislabeled_or_unbound_artifacts(tmp_path, monkeypatch, corruption):
    from pathlib import Path

    workload = Workload(
        "units",
        lambda: np.arange(4.0),
        lambda: np.arange(4.0),
        4,
        fixture_metadata={"rows": 4, "target_hash": "known"},
    )
    stub_worker(monkeypatch, workload)
    result = run.worker(settings(gate_only=True, parity_artifacts_dir=tmp_path / "gate"))
    receipt = result["parity_artifacts"]["primary"]
    path = Path(receipt["manifest_path"])
    manifest = json.loads(path.read_bytes())
    if corruption in {"case", "tier", "seed"}:
        manifest["metadata"][corruption] = "different"
    elif corruption == "roles":
        manifest["outputs"]["wrong"] = manifest["outputs"].pop("rastropy")
    elif corruption == "missing_reference":
        manifest["outputs"]["astropy"]["blob"] = "0" * 64
    elif corruption == "blob_key":
        key = next(iter(manifest["blobs"]))
        manifest["blobs"]["0" * 64] = manifest["blobs"].pop(key)
    elif corruption == "warnings":
        manifest["metadata"]["warnings"]["astropy"] = [["Warning", "different"]]
    elif corruption == "array_class":
        manifest["outputs"]["astropy"]["class"] = "astropy.table.Table"
    elif corruption == "missing_shape":
        del manifest["outputs"]["astropy"]["shape"]
    elif corruption == "reported_identity":
        result["source_sha256"] = "different"
    else:
        manifest["metadata"]["fixture"] = {"rows": 3}
    raw = (json.dumps(manifest) + "\n").encode()
    path.write_bytes(raw)
    receipt["manifest_sha256"] = hashlib.sha256(raw).hexdigest()
    args = settings(
        expected_source_sha256="source",
        expected_runtime_sha256="runtime",
        expected_inputs_sha256="inputs",
    )
    with pytest.raises(ValueError):
        run._check_gate_artifacts(result, tmp_path / "gate", args)


@pytest.mark.parametrize(
    "metrics",
    [
        {"speedup_bootstrap_95_interval": [100, 200]},
        {"aa_ratio": 1},
        {"aa_bootstrap_95_interval": [0.99, 1.01]},
        {"algorithm_controls": {"control": {"speedup_vs_astropy": 1000}}},
        {"algorithm_controls": {"control": {"timing_key": "hidden"}}},
    ],
)
def test_validation_only_rejects_all_performance_claims(tmp_path, monkeypatch, metrics):
    output = tmp_path / "result.json"
    result = {
        "case": "units",
        "tier": "smoke",
        "status": "validated",
        "performance_measured": False,
        **metrics,
    }
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "benchmarks.run",
            "--cases",
            "units",
            "--tier",
            "smoke",
            "--gate-only",
            "--output",
            str(output),
        ],
    )
    monkeypatch.setattr(
        run,
        "_metadata",
        lambda args: {
            "source_sha256": "source",
            "runtime_sha256": "runtime",
            "inputs_sha256": "inputs",
        },
    )
    monkeypatch.setattr(run, "_estimate", lambda *args: (160, False))
    monkeypatch.setattr(
        run.subprocess,
        "run",
        lambda cmd, **kwargs: subprocess.CompletedProcess(
            cmd, 0, stdout=json.dumps(result), stderr=""
        ),
    )
    with pytest.raises(SystemExit) as error:
        run.main()
    assert error.value.code == 1
    assert json.loads(output.read_bytes())["results"][0]["status"] == "failed"
