"""Save inspectable numerical gate outputs without pickle or timing claims.

The manifest binds complete NPY file bytes and records the producer's live
array layout. Reloading an NPY file does not reproduce ownership, aliasing,
strides, writeability, or the producer's process state. Those observations are
explicitly separate from the saved numerical values.
"""

from __future__ import annotations

import hashlib
import json
import math
import shutil
import tempfile
from collections.abc import Mapping
from pathlib import Path

import numpy as np
from astropy import units as u
from astropy.coordinates import Angle, Distance
from astropy.table import Column, MaskedColumn, Table

_FLAGS = ("C_CONTIGUOUS", "F_CONTIGUOUS", "OWNDATA", "WRITEABLE", "ALIGNED")
_STORAGE_SCOPE = (
    "Array strides and flags are producer observations only. NPY files preserve numerical "
    "values, dtype and shape; loading them does not reconstruct live ownership, aliasing, "
    "strides, writeability, or process state and is not a storage-equivalence proof."
)


def _class_name(value):
    cls = type(value)
    return f"{cls.__module__}.{cls.__qualname__}"


def _plain_json(value, location="metadata", active=None):
    """Copy plain JSON data, rejecting coercions and non-finite JSON numbers."""
    if value is None or type(value) in (str, bool, int):
        return value
    if type(value) is float:
        if not math.isfinite(value):
            raise ValueError(f"{location}: metadata numbers must be finite")
        return value
    if type(value) not in (dict, list):
        raise TypeError(f"{location}: plain JSON data required, got {_class_name(value)}")
    if active is None:
        active = set()
    if id(value) in active:
        raise ValueError(f"{location}: cyclic metadata is unsupported")
    active.add(id(value))
    try:
        if type(value) is list:
            return [
                _plain_json(item, f"{location}[{index}]", active)
                for index, item in enumerate(value)
            ]
        if any(type(key) is not str for key in value):
            raise TypeError(f"{location}: metadata dictionary keys must be strings")
        return {
            key: _plain_json(item, f"{location}[{key!r}]", active) for key, item in value.items()
        }
    finally:
        active.remove(id(value))


def _numeric_dtype(array, location):
    if array.dtype.metadata is not None:
        raise TypeError(f"{location}: dtype metadata is unsupported")
    if array.dtype.kind not in "buifc" or array.dtype.hasobject:
        raise TypeError(f"{location}: non-object numeric dtype required, got {array.dtype}")


def _file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


class _Writer:
    def __init__(self, directory):
        self.directory = directory
        self.blobs = {}
        self.active = set()

    def blob(self, array):
        # Hash complete NPY bytes, including the dtype/shape/order header. NPY
        # itself stores contiguous values, not the source array's stride graph.
        with tempfile.NamedTemporaryFile(
            prefix=".pending-", suffix=".npy", dir=self.directory / "blobs", delete=False
        ) as stream:
            temporary = Path(stream.name)
            np.save(stream, array, allow_pickle=False)
        digest = _file_digest(temporary)
        destination = self.directory / "blobs" / f"{digest}.npy"
        if digest in self.blobs:
            if _file_digest(destination) != digest:
                raise ValueError("saved numerical blob changed during artifact creation")
            temporary.unlink()
        else:
            # The destination is inside our exclusively created directory.
            # Exclusive creation also refuses unexpected files at blob paths.
            with temporary.open("rb") as source, destination.open("xb") as target:
                shutil.copyfileobj(source, target)
            temporary.unlink()
            if _file_digest(destination) != digest:
                raise ValueError("saved numerical blob differs from its content hash")
            self.blobs[digest] = {
                "path": f"blobs/{digest}.npy",
                "sha256": digest,
                "bytes": destination.stat().st_size,
                "format": "npy",
                "allow_pickle": False,
            }
        return digest

    def catalog(self, table, location):
        from rastropy.table import Table as LocalTable

        if type(table) not in (Table, LocalTable):
            raise TypeError(f"{location}: unsupported table class {_class_name(table)}")
        columns = []
        for name, col in table.columns.items():
            if type(col) not in (Column, MaskedColumn):
                raise TypeError(f"{location}: unsupported column class {_class_name(col)}")
            item = {
                "name": name,
                "class": _class_name(col),
                "data": self.encode(np.asarray(col), location + ".data"),
                "unit": None if col.unit is None else col.unit.to_string(),
                "format": _plain_json(col.format),
                "description": _plain_json(col.description),
                "meta": _plain_json(col.meta),
            }
            if type(col) is MaskedColumn:
                item.update(
                    mask=self.encode(col.mask, location + ".mask"),
                    fill_value=self.encode(np.asarray(col.fill_value), location + ".fill_value"),
                    hardmask=bool(col.hardmask),
                )
            columns.append(item)
        return {
            "kind": "numeric_table",
            "class": _class_name(table),
            "masked": bool(table.masked),
            "meta": _plain_json(table.meta),
            "columns": columns,
        }

    def encode(self, value, location):
        if isinstance(value, Table):
            return self.catalog(value, location)
        if np.ma.isMaskedArray(value):
            raise TypeError(f"{location}: masked outputs are unsupported")
        if type(value) in (np.ndarray, u.Quantity, Angle, Distance):
            _numeric_dtype(value, location)
            array = value.view(np.ndarray) if isinstance(value, u.Quantity) else value
            return {
                "kind": "array",
                "class": _class_name(value),
                "unit": value.unit.to_string() if isinstance(value, u.Quantity) else None,
                "dtype": value.dtype.str,
                "shape": list(value.shape),
                "producer_observations": {
                    "strides": list(value.strides),
                    "flags": {flag: bool(value.flags[flag]) for flag in _FLAGS},
                },
                "blob": self.blob(array),
            }
        if isinstance(value, np.generic):
            array = np.asarray(value)
            if type(value) is not array.dtype.type:
                raise TypeError(f"{location}: custom NumPy scalar classes are unsupported")
            _numeric_dtype(array, location)
            return {
                "kind": "numpy_scalar",
                "class": _class_name(value),
                "dtype": array.dtype.str,
                "shape": [],
                "blob": self.blob(array),
            }
        if value is None or type(value) in (str, bool, int):
            return {"kind": "python_scalar", "class": _class_name(value), "value": value}
        if type(value) in (float, complex):
            # NPY also retains signed zero, infinities, NaNs and complex values
            # without introducing nonstandard NaN/Infinity tokens into JSON.
            array = np.asarray(value)
            return {
                "kind": "python_scalar",
                "class": _class_name(value),
                "dtype": array.dtype.str,
                "shape": [],
                "blob": self.blob(array),
            }
        if type(value) not in (tuple, list, dict):
            raise TypeError(f"{location}: unsupported output class {_class_name(value)}")
        if id(value) in self.active:
            raise ValueError(f"{location}: cyclic output containers are unsupported")
        self.active.add(id(value))
        try:
            if type(value) is dict:
                if any(type(key) is not str for key in value):
                    raise TypeError(f"{location}: output dictionary keys must be strings")
                children = {
                    key: self.encode(item, f"{location}[{key!r}]") for key, item in value.items()
                }
            else:
                children = [
                    self.encode(item, f"{location}[{index}]") for index, item in enumerate(value)
                ]
            return {"kind": "container", "class": _class_name(value), "items": children}
        finally:
            self.active.remove(id(value))


def save_gate_outputs(directory, outputs: Mapping, metadata) -> dict:
    """Write a fresh numerical artifact and return its manifest path/hash.

    ``outputs`` maps string role names to exact numeric ndarray, Quantity, Angle or Distance
    objects, numeric NumPy scalars, Python scalar values, or recursively nested
    exact tuples, lists and string-key dictionaries. Numeric Table outputs
    record Column/MaskedColumn values (including hidden payloads), masks and
    attributes. Group caches, indices and aliasing are outside this encoding.
    Standalone masks, other subclasses, object/non-numeric dtypes and dtype
    metadata reject.
    ``metadata`` must be plain JSON data, with finite JSON numbers.

    Full NPY bytes are content-addressed by SHA-256 and never use pickle. The
    final manifest is written only after all outputs succeed; any failure
    removes this call's newly created directory and returns no success receipt.
    An existing destination is always refused. The caller must bind the receipt
    to independently trusted source/runtime/input identities and keep artifact
    creation outside its measurement clocks. This function asserts no parity.
    """
    if not isinstance(outputs, Mapping):
        raise TypeError("outputs must be a mapping of string roles to values")
    roles = list(outputs.items())
    if any(type(role) is not str for role, _value in roles):
        raise TypeError("output roles must be strings")
    copied_metadata = _plain_json(metadata)
    destination = Path(directory).absolute()
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.mkdir(mode=0o700)
    try:
        (destination / "blobs").mkdir()
        writer = _Writer(destination)
        tree = {role: writer.encode(value, f"outputs[{role!r}]") for role, value in roles}
        manifest = {
            "schema": 1,
            "kind": "benchmark-gate-outputs",
            "metadata": copied_metadata,
            "storage_scope": _STORAGE_SCOPE,
            "outputs": tree,
            "blobs": writer.blobs,
        }
        encoded = (json.dumps(manifest, indent=2, allow_nan=False) + "\n").encode("utf-8")
        manifest_path = destination / "manifest.json"
        with manifest_path.open("xb") as stream:
            stream.write(encoded)
        digest = hashlib.sha256(encoded).hexdigest()
        if _file_digest(manifest_path) != digest:
            raise ValueError("saved manifest differs from its content hash")
        return {
            "manifest_path": str(manifest_path),
            "manifest_sha256": digest,
            "blob_count": len(writer.blobs),
            "storage_observations_are_producer_only": True,
        }
    except BaseException:
        shutil.rmtree(destination)
        raise
