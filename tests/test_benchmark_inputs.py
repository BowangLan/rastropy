"""Byte-identity guards must prevent mixed-input timing and RSS records.

Temporary opaque files suffice for generic identity tests; only the ZTF case
needs tiny local Parquet. No measurements, library builds or network are used.
"""

import hashlib
import json
import os
import subprocess
from argparse import Namespace
from pathlib import Path

import numpy as np
import pytest

from benchmarks import run, ztf
from benchmarks.workloads import Workload


def args(**overrides):
    defaults = dict(
        worker="units",
        tier="smoke",
        seed=17,
        repeats=1,
        warmups=0,
        image_fits=None,
        catalog_fits=None,
        photometry_archive=None,
        ztf_parquet=None,
        ztf_row_groups=None,
        memory_backend=None,
    )
    return Namespace(**(defaults | overrides))


def identity(path):
    return {
        "path": str(path.resolve()),
        "bytes": path.stat().st_size,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    }


def guard_other_identities(monkeypatch):
    # Source/binary mutation have independent tests. Keep these fixed so only
    # the actual on-disk input guard can determine the result here.
    monkeypatch.setattr(run, "_check_source", lambda expected=None: "source")
    monkeypatch.setattr(run, "_check_runtime", lambda expected=None: "runtime")
    monkeypatch.setattr(run, "_bootstrap_speedup", lambda *a: [1.0, 1.0])


def test_empty_input_identity_is_stable_and_valid_without_optional_readers(monkeypatch):
    monkeypatch.setattr(ztf, "ztf_layout", lambda *a, **k: pytest.fail("no ZTF input was given"))
    expected = hashlib.sha256(b"{}").hexdigest()
    assert run._input_files(Namespace()) == {}
    assert run._check_inputs(Namespace()) == expected
    assert run._check_inputs(args(), expected) == expected


def test_every_supplied_generic_role_records_exact_regular_bytes_and_resolved_path(tmp_path):
    fields = {}
    for name, content in [
        ("image_fits", b"image bytes\x00\xff"),
        ("catalog_fits", b"catalog bytes"),
        ("photometry_archive", b"archive bytes"),
    ]:
        path = tmp_path / name
        path.write_bytes(content)
        fields[name] = path
    expected = {name: identity(path) for name, path in fields.items()}
    actual = run._input_files(args(**fields))
    assert actual == expected
    expected_hash = hashlib.sha256(json.dumps(expected, sort_keys=True).encode()).hexdigest()
    assert run._check_inputs(args(**fields)) == expected_hash


def test_identical_content_at_a_different_path_has_distinct_provenance(tmp_path):
    first, second = tmp_path / "first.bin", tmp_path / "second.bin"
    first.write_bytes(b"identical content")
    second.write_bytes(first.read_bytes())
    first_identity = run._check_inputs(args(image_fits=first))
    assert identity(first)["sha256"] == identity(second)["sha256"]
    assert run._check_inputs(args(image_fits=second)) != first_identity
    with pytest.raises(RuntimeError, match="mixed-input"):
        run._check_inputs(args(image_fits=second), first_identity)


def test_ztf_metadata_bounds_run_before_full_input_hash_open(tmp_path, monkeypatch):
    path = tmp_path / "not-opened.parquet"
    checked = []

    def reject_layout(source, row_groups):
        assert source == path and row_groups == [1]
        checked.append(True)
        raise ValueError("metadata resource bound rejected")

    monkeypatch.setattr(ztf, "ztf_layout", reject_layout)
    monkeypatch.setattr(run.os, "open", lambda *a: pytest.fail("full hashing preceded ZTF bounds"))
    with pytest.raises(ValueError, match="resource bound"):
        run._input_files(args(ztf_parquet=path, ztf_row_groups=[1]))
    assert checked == [True]


def test_ztf_identity_is_whole_original_file_even_for_selected_row_groups(tmp_path, monkeypatch):
    from test_ztf_inputs import parquet, pq

    path = parquet(tmp_path)
    monkeypatch.setattr(
        pq.ParquetFile, "read_row_group", lambda *a, **k: pytest.fail("decoded data")
    )
    monkeypatch.setattr(pq.ParquetFile, "read", lambda *a, **k: pytest.fail("decoded data"))
    expected = {"ztf_parquet": identity(path)}
    assert run._input_files(args(ztf_parquet=path, ztf_row_groups=[1])) == expected
    assert run._input_files(args(ztf_parquet=path, ztf_row_groups=[0])) == expected


@pytest.mark.parametrize("mutation", ["append", "same_size", "replace_inode"])
def test_in_hash_descriptor_or_path_change_is_rejected(tmp_path, monkeypatch, mutation):
    path = tmp_path / "changing.bin"
    path.write_bytes(b"original input payload")
    original_sha256 = hashlib.sha256
    mutated = []

    class ChangingHash:
        def __init__(self, payload=b""):
            self.hasher = original_sha256(payload)

        def update(self, payload):
            self.hasher.update(payload)
            if mutated:
                return
            mutated.append(True)
            if mutation == "append":
                with path.open("ab") as stream:
                    stream.write(b" changed")
            elif mutation == "same_size":
                content = path.read_bytes()
                path.write_bytes(bytes([content[0] ^ 0xFF]) + content[1:])
                status = path.stat()
                os.utime(path, ns=(status.st_atime_ns, status.st_mtime_ns + 1_000_000_000))
            else:
                replacement = tmp_path / "replacement.bin"
                replacement.write_bytes(path.read_bytes())
                replacement.replace(path)  # Same bytes, different original path/inode snapshot.

        def hexdigest(self):
            return self.hasher.hexdigest()

    monkeypatch.setattr(run.hashlib, "sha256", ChangingHash)
    with pytest.raises(RuntimeError, match="input changed during hashing"):
        run._input_files(args(image_fits=path))
    assert mutated == [True]


def test_fifo_input_is_rejected_without_blocking_or_reading(tmp_path):
    if not hasattr(os, "mkfifo"):
        pytest.skip("FIFO is not available on this platform")
    path = tmp_path / "input.fifo"
    os.mkfifo(path)
    with pytest.raises(ValueError, match="regular local files"):
        run._input_files(args(image_fits=path))


def test_directory_input_is_rejected_before_hashing(tmp_path, monkeypatch):
    monkeypatch.setattr(run.hashlib, "sha256", lambda *a: pytest.fail("directory was hashed"))
    with pytest.raises((ValueError, IsADirectoryError)):
        run._input_files(args(catalog_fits=tmp_path))


@pytest.mark.parametrize("kind", ["image_fits", "catalog_fits", "photometry_archive"])
def test_coordinator_input_mismatch_rejects_worker_before_fixture_setup(
    tmp_path, monkeypatch, kind
):
    path = tmp_path / "input.bin"
    path.write_bytes(b"original")
    arguments = args(**{kind: path})
    arguments.expected_inputs_sha256 = run._check_inputs(arguments)
    path.write_bytes(b"changed before worker")
    guard_other_identities(monkeypatch)
    monkeypatch.setattr(run, "build", lambda *a: pytest.fail("mixed input reached build"))
    with pytest.raises(RuntimeError, match="inputs changed.*mixed-input"):
        run.worker(arguments)


def test_mutation_in_a_timed_call_rejects_result_after_sampling(tmp_path, monkeypatch):
    path = tmp_path / "input.bin"
    path.write_bytes(b"original")
    arguments = args(image_fits=path)
    guard_other_identities(monkeypatch)
    calls, samples = [], []

    def reference():
        return np.ones(1)

    def candidate():
        calls.append(True)
        if len(calls) == 2:  # First call is the parity gate, second is a timed call.
            path.write_bytes(b"changed during timed operation")
        return np.ones(1)

    monkeypatch.setattr(run, "build", lambda *a: Workload("units", reference, candidate, 1))

    def sample(call):
        samples.append(call)
        call()
        return 1.0

    monkeypatch.setattr(run, "_sample", sample)
    with pytest.raises(RuntimeError, match="inputs changed.*mixed-input"):
        run.worker(arguments)
    assert len(calls) == 2 and len(samples) == 3


@pytest.mark.parametrize("backend", ["astropy", "rastropy"])
def test_mutation_in_a_memory_call_rejects_rss_result(tmp_path, monkeypatch, backend):
    path = tmp_path / "input.bin"
    path.write_bytes(b"original")
    guard_other_identities(monkeypatch)
    called = []

    def operation(name):
        called.append(name)
        path.write_bytes(b"changed during RSS operation")
        return np.ones(1)

    workload = Workload("units", lambda: operation("astropy"), lambda: operation("rastropy"), 1)
    monkeypatch.setattr(run, "build", lambda *a: workload)
    with pytest.raises(RuntimeError, match="inputs changed.*mixed-input"):
        run.worker(args(image_fits=path, memory_backend=backend))
    assert called == [backend]


@pytest.mark.parametrize("backend", [None, "astropy", "rastropy"])
def test_unchanged_worker_returns_same_input_signature_for_timing_and_rss(
    tmp_path, monkeypatch, backend
):
    path = tmp_path / "input.bin"
    path.write_bytes(b"stable original")
    arguments = args(image_fits=path, memory_backend=backend)
    expected = run._check_inputs(arguments)
    guard_other_identities(monkeypatch)
    monkeypatch.setattr(
        run, "build", lambda *a: Workload("units", lambda: np.ones(1), lambda: np.ones(1), 1)
    )
    monkeypatch.setattr(run, "_sample", lambda call: 1.0)
    result = run.worker(arguments)
    assert result["validation_runtime"] == run._validation_runtime()
    assert result["inputs_sha256"] == expected
    assert identity(path)["sha256"] == hashlib.sha256(b"stable original").hexdigest()
    if backend is None:
        assert result["status"] == "passed"
    else:
        assert result["peak_rss_mib"] > 0


@pytest.mark.parametrize("backend", [None, "astropy", "rastropy"])
def test_worker_command_forwards_the_exact_expected_input_signature(tmp_path, backend):
    path = tmp_path / "input.bin"
    path.write_bytes(b"stable")
    arguments = args(image_fits=path)
    arguments.expected_inputs_sha256 = run._check_inputs(arguments)
    command = run._worker_cmd(arguments, "units", "smoke", backend)
    assert command.count("--expected-inputs-sha256") == 1
    assert (
        command[command.index("--expected-inputs-sha256") + 1] == arguments.expected_inputs_sha256
    )
    assert command[command.index("--image-fits") + 1] == str(path.resolve())
    if backend:
        assert command[command.index("--memory-backend") + 1] == backend
    else:
        assert "--memory-backend" not in command


def test_metadata_records_the_same_sources_and_content_identity(tmp_path, monkeypatch):
    monkeypatch.chdir(Path(run.__file__).resolve().parents[1])
    path = tmp_path / "input.bin"
    path.write_bytes(b"stable original")
    arguments = args(catalog_fits=path)
    expected_sources = {"catalog_fits": identity(path)}
    expected_digest = run._check_inputs(arguments)
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **k: "test")
    metadata = run._metadata(arguments)
    assert metadata["sources"] == expected_sources
    assert metadata["inputs_sha256"] == expected_digest
    assert metadata["runtime_sha256"] == run._digest_files(metadata["runtime_identity"])
    assert metadata["versions"] == metadata["runtime_identity"]["versions"]
