"""Saved gate values are independently readable and fail closed on bad inputs."""

import hashlib
import json
from pathlib import Path

import astropy.units as u
import numpy as np
import pytest

from benchmarks import parity_artifacts
from benchmarks.parity_artifacts import save_gate_outputs

FLAGS = ("C_CONTIGUOUS", "F_CONTIGUOUS", "OWNDATA", "WRITEABLE", "ALIGNED")


def read_artifact(receipt):
    """An independent reader checks bytes before opening numerical payloads."""
    path = Path(receipt["manifest_path"])
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != receipt["manifest_sha256"]:
        raise ValueError("manifest digest differs")
    manifest = json.loads(raw)
    arrays = {}
    for digest, blob in manifest["blobs"].items():
        payload = path.parent / blob["path"]
        raw = payload.read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest or blob["sha256"] != digest:
            raise ValueError("blob digest differs")
        assert len(raw) == blob["bytes"]
        assert blob["allow_pickle"] is False
        arrays[digest] = np.load(payload, allow_pickle=False)
    return manifest, arrays


def snapshot(array):
    return {
        "bytes": np.asarray(array).tobytes(),
        "shape": array.shape,
        "dtype": array.dtype,
        "strides": array.strides,
        "flags": {flag: bool(array.flags[flag]) for flag in FLAGS},
        "base": array.base,
        "unit": getattr(array, "unit", None),
    }


def assert_preserved(array, before):
    assert np.asarray(array).tobytes() == before["bytes"]
    assert array.shape == before["shape"] and array.dtype == before["dtype"]
    assert array.strides == before["strides"]
    assert {flag: bool(array.flags[flag]) for flag in FLAGS} == before["flags"]
    assert array.base is before["base"]
    assert getattr(array, "unit", None) is before["unit"]


def test_values_live_layout_and_units_are_separately_recorded_without_mutation(tmp_path):
    source = np.arange(48, dtype=np.float64).reshape(6, 8)
    source.flags.writeable = False
    outputs = {
        "reference": source[::-2, ::3],
        "candidate": np.asfortranarray(source),
        "control": u.Quantity(source[:, ::2], u.Mpc, copy=False),
        "endian": source.astype(">f8"),
        "empty": np.empty((0, 3), dtype=np.complex128),
        "zero_dimensional": np.array(-0.0),
    }
    before = {role: snapshot(value) for role, value in outputs.items()}
    metadata = {"source_sha256": "source", "runtime": ["python", 3], "input": {"seed": 12}}
    receipt = save_gate_outputs(tmp_path / "gate", outputs, metadata)
    manifest, arrays = read_artifact(receipt)
    assert manifest["schema"] == 1 and manifest["kind"] == "benchmark-gate-outputs"
    assert manifest["metadata"] == metadata
    assert receipt["storage_observations_are_producer_only"] is True
    assert "producer observations only" in manifest["storage_scope"]
    assert "not a storage-equivalence proof" in manifest["storage_scope"]
    for role, value in outputs.items():
        node = manifest["outputs"][role]
        expected_class = "astropy.units.quantity.Quantity" if role == "control" else "numpy.ndarray"
        assert node["class"] == expected_class
        assert node["unit"] == ("Mpc" if role == "control" else None)
        assert node["dtype"] == value.dtype.str
        assert node["shape"] == list(value.shape)
        assert node["producer_observations"] == {
            "strides": list(value.strides),
            "flags": before[role]["flags"],
        }
        loaded = arrays[node["blob"]]
        assert type(loaded) is np.ndarray and loaded.dtype == value.dtype
        assert loaded.shape == value.shape
        assert loaded.tobytes() == np.asarray(value).tobytes()
        assert_preserved(value, before[role])
    # A strided, read-only source deliberately reloads as a different storage
    # layout; the manifest does not misrepresent it as reconstructed evidence.
    loaded = arrays[manifest["outputs"]["reference"]["blob"]]
    assert loaded.strides != outputs["reference"].strides and loaded.flags.writeable
    assert arrays[manifest["outputs"]["candidate"]["blob"]].flags.f_contiguous


def test_duplicate_npy_bytes_share_one_blob_but_class_and_unit_remain_per_node(tmp_path):
    base = np.arange(20, dtype=np.int64)
    strided = base[::2]
    outputs = {
        "reference": strided,
        "candidate": strided.copy(),
        "control": u.Quantity(strided.copy(), u.km, dtype=np.int64),
    }
    manifest, arrays = read_artifact(save_gate_outputs(tmp_path / "gate", outputs, {}))
    assert len(arrays) == 1
    assert len({node["blob"] for node in manifest["outputs"].values()}) == 1
    assert len(list((tmp_path / "gate" / "blobs").iterdir())) == 1
    assert manifest["outputs"]["reference"]["producer_observations"]["strides"] == [16]
    assert manifest["outputs"]["candidate"]["producer_observations"]["strides"] == [8]
    assert manifest["outputs"]["control"]["unit"] == "km"


def test_scalar_types_nested_containers_and_nonfinite_values_remain_inspectable(tmp_path):
    values = (
        np.float32(-0.0),
        [np.int16(4), np.bool_(True), np.complex128(2 + 3j)],
        {"label": "age", "none": None, "count": 2**80, "bool": False},
        float("nan"),
        float("inf"),
        1.5,
        2 + 4j,
    )
    manifest, arrays = read_artifact(
        save_gate_outputs(tmp_path / "gate", {"reference": values}, {})
    )
    tree = manifest["outputs"]["reference"]
    assert tree["class"] == "builtins.tuple"
    first, nested, mapping, nan, inf, real, complex_value = tree["items"]
    assert first["class"] == "numpy.float32" and first["dtype"] == "<f4"
    assert first["shape"] == [] and np.signbit(arrays[first["blob"]])
    assert nested["class"] == "builtins.list"
    assert [node["class"] for node in nested["items"]] == [
        "numpy.int16",
        "numpy.bool",
        "numpy.complex128",
    ]
    assert mapping["class"] == "builtins.dict"
    assert mapping["items"]["count"]["value"] == 2**80
    assert mapping["items"]["none"]["value"] is None
    assert np.isnan(arrays[nan["blob"]]) and np.isposinf(arrays[inf["blob"]])
    assert arrays[real["blob"]] == 1.5
    assert arrays[complex_value["blob"]] == 2 + 4j


@pytest.mark.parametrize("existing", ["directory", "file", "symlink"])
def test_fresh_destination_refuses_existing_paths_without_overwriting(tmp_path, existing):
    destination = tmp_path / "gate"
    protected = tmp_path / "protected"
    protected.mkdir()
    (protected / "sentinel").write_bytes(b"unchanged")
    if existing == "directory":
        destination.mkdir()
        (destination / "sentinel").write_bytes(b"unchanged")
    elif existing == "file":
        destination.write_bytes(b"unchanged")
    else:
        destination.symlink_to(protected, target_is_directory=True)
    with pytest.raises(FileExistsError):
        save_gate_outputs(destination, {"reference": np.arange(3)}, {})
    assert (protected / "sentinel").read_bytes() == b"unchanged"
    if existing == "file":
        assert destination.read_bytes() == b"unchanged"
    else:
        assert (destination / "sentinel").read_bytes() == b"unchanged"
        assert not (destination / "manifest.json").exists()


class ArraySubclass(np.ndarray):
    pass


@pytest.mark.parametrize(
    "value, message",
    [
        (np.array([object()], dtype=object), "numeric dtype"),
        (np.array(["x"]), "numeric dtype"),
        (np.array([(1,)], dtype=[("a", "i4")]), "numeric dtype"),
        (np.array([1], dtype=np.dtype("f8", metadata={})), "dtype metadata"),
        (np.ma.array([1.0], mask=[False]), "masked"),
        (np.ones(2).view(ArraySubclass), "unsupported output class"),
        (u.Quantity([1.0], u.m).view(ArraySubclass), "unsupported output class"),
        (np.str_("text"), "numeric dtype"),
        ({1: np.ones(2)}, "dictionary keys"),
        (object(), "unsupported output class"),
    ],
)
def test_unsupported_late_output_cleans_up_all_prior_blobs(tmp_path, value, message):
    directory = tmp_path / "gate"
    with pytest.raises(TypeError, match=message):
        save_gate_outputs(directory, {"reference": np.arange(3), "candidate": value}, {})
    assert not directory.exists()


@pytest.mark.parametrize("metadata", [{"bad": np.int64(2)}, {1: "bad"}, {"nan": np.nan}, (1,)])
def test_metadata_must_be_plain_finite_json_before_creating_artifacts(tmp_path, metadata):
    directory = tmp_path / "gate"
    with pytest.raises((TypeError, ValueError), match="metadata"):
        save_gate_outputs(directory, {"reference": np.arange(3)}, metadata)
    assert not directory.exists()


def test_container_cycles_roles_and_custom_quantity_reject_without_artifacts(tmp_path):
    class CustomQuantity(u.Quantity):
        pass

    cyclic = []
    cyclic.append(cyclic)
    bad_outputs = [
        {"reference": cyclic},
        {"reference": CustomQuantity([1], u.m)},
        {1: np.arange(3)},
    ]
    for index, outputs in enumerate(bad_outputs):
        directory = tmp_path / str(index)
        with pytest.raises((TypeError, ValueError)):
            save_gate_outputs(directory, outputs, {})
        assert not directory.exists()
    metadata = {}
    metadata["cycle"] = metadata
    with pytest.raises(ValueError, match="cyclic metadata"):
        save_gate_outputs(tmp_path / "metadata", {"reference": np.arange(3)}, metadata)
    assert not (tmp_path / "metadata").exists()


def test_write_failure_and_corruption_never_return_a_partial_success(tmp_path, monkeypatch):
    original = parity_artifacts.shutil.copyfileobj

    def corrupt(source, target):
        original(source, target)
        target.seek(0)
        target.write(b"corrupt")

    monkeypatch.setattr(parity_artifacts.shutil, "copyfileobj", corrupt)
    with pytest.raises(ValueError, match="content hash"):
        save_gate_outputs(tmp_path / "corrupt", {"reference": np.arange(3)}, {})
    assert not (tmp_path / "corrupt").exists()

    def fail(*args, **kwargs):
        raise OSError("write failed")

    monkeypatch.setattr(parity_artifacts.shutil, "copyfileobj", fail)
    with pytest.raises(OSError, match="write failed"):
        save_gate_outputs(tmp_path / "failed", {"reference": np.arange(3)}, {})
    assert not (tmp_path / "failed").exists()


@pytest.mark.parametrize("member", ["manifest", "blob"])
def test_independent_reader_detects_corruption_from_receipt_hashes(tmp_path, member):
    receipt = save_gate_outputs(tmp_path / "gate", {"reference": np.arange(3)}, {})
    manifest, _arrays = read_artifact(receipt)
    path = Path(receipt["manifest_path"])
    if member == "blob":
        path = path.parent / next(iter(manifest["blobs"].values()))["path"]
    original = path.read_bytes()
    path.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
    with pytest.raises(ValueError, match=f"{member} digest differs"):
        read_artifact(receipt)
