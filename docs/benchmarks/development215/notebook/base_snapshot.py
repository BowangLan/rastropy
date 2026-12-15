"""Typed, content-addressed producer observations. Imports science only on construction.

Derived from Root original-profile/worker02.py name/Snapshot, with streaming
hashing and global blob dedup. Stored arrays prove type/shape/bytes; live class,
layout, ownership, units and metadata remain producer observations.
"""

import hashlib
import os
import struct
from pathlib import Path

CHUNK = 1024 * 1024


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while data := stream.read(CHUNK):
            h.update(data)
    return h.hexdigest()


def name(value):
    cls = type(value)
    return cls.__module__ + "." + cls.__qualname__


def payload_sha(np, array):
    h = hashlib.sha256()
    if array.flags.c_contiguous:
        view = memoryview(array).cast("B")
        for start in range(0, view.nbytes, CHUNK):
            h.update(view[start : start + CHUNK])
    else:
        iterator = np.nditer(
            array,
            flags=["external_loop", "buffered", "zerosize_ok"],
            op_flags=["readonly"],
            order="C",
            buffersize=max(1, CHUNK // array.dtype.itemsize),
        )
        for chunk in iterator:
            h.update(chunk.tobytes(order="C"))
    return h.hexdigest()


def signature(value):
    """Remove storage references only; never remove observable byte/type fields."""
    if type(value) is dict:
        return {k: signature(v) for k, v in value.items() if k != "blob"}
    if type(value) is list:
        return [signature(v) for v in value]
    return value


class BlobStore:
    def __init__(self, root, np, limit_bytes=512 * 2**20):
        self.root, self.np, self.limit_bytes = Path(root), np, limit_bytes
        self.root.mkdir()
        self.total_bytes, self.created = 0, 0
        self.known = {}

    def put(self, array, payload_digest):
        # A matching dtype/shape/payload key avoids serializing identical arrays
        # repeatedly. Cryptographic collision resistance is an explicit premise.
        key = (
            array.dtype.str,
            tuple(array.shape),
            bool(array.flags.f_contiguous and not array.flags.c_contiguous),
            payload_digest,
        )
        if key in self.known:
            return dict(self.known[key])
        temp = self.root / (".new-" + str(self.created) + ".npy")
        self.created += 1
        with temp.open("xb") as stream:
            self.np.save(stream, array, allow_pickle=False)
        file_sha = sha(temp)
        target = self.root / (file_sha + ".npy")
        size = temp.stat().st_size
        if target.exists():
            assert target.stat().st_size == size and sha(target) == file_sha
            temp.unlink()
        else:
            # Refusal retains the newly written bytes for diagnosis. The caller
            # stops; nothing is trimmed, normalized or silently discarded.
            if self.total_bytes + size > self.limit_bytes:
                raise MemoryError(
                    "content-addressed artifact budget exceeded; new exact bytes retained at "
                    + str(temp)
                )
            os.rename(temp, target)
            self.total_bytes += size
        row = {"file": "blobs/" + target.name, "bytes": size, "sha256": file_sha}
        self.known[key] = row
        return dict(row)


class Snapshot:
    def __init__(self, store, *, save=True):
        import numpy as np
        from astropy import units as u
        from astropy.io.fits.card import UNDEFINED, Undefined
        from astropy.time import Time
        from astropy.utils.masked import get_data_and_mask

        self.np, self.u, self.Time = np, u, Time
        self.UNDEFINED, self.Undefined = UNDEFINED, Undefined
        self.get_data_and_mask = get_data_and_mask
        self.store, self.save, self.rows = store, save, []

    def array(self, original, label):
        value = self.np.asarray(original)
        assert not value.dtype.hasobject and value.dtype.fields is None
        digest = payload_sha(self.np, value)
        row = {
            "label": label,
            "source_class": name(original),
            "dtype": value.dtype.str,
            "shape": list(value.shape),
            "strides": list(value.strides),
            "flags": {
                k: bool(value.flags[k])
                for k in (
                    "C_CONTIGUOUS",
                    "F_CONTIGUOUS",
                    "OWNDATA",
                    "WRITEABLE",
                    "ALIGNED",
                    "WRITEBACKIFCOPY",
                )
            },
            "base_class": None if value.base is None else name(value.base),
            "payload_bytes": value.size * value.dtype.itemsize,
            "payload_sha256": digest,
        }
        if self.save:
            row["blob"] = self.store.put(value, digest)
        ident = len(self.rows)
        self.rows.append(row)
        return {"array_ref": ident}

    def encode(self, value, label):
        if value is None or type(value) in (str, int, bool):
            return {"type": name(value), "value": value}
        if type(value) is float:
            return {"type": name(value), "bits_be": struct.pack(">d", value).hex()}
        if isinstance(value, self.np.generic):
            return {
                "type": name(value),
                "dtype": value.dtype.str,
                "bytes_hex": value.tobytes().hex(),
            }
        if isinstance(value, self.u.UnitBase):
            return {"type": name(value), "unit": str(value)}
        if type(value) is self.Undefined:
            return {
                "type": name(value),
                "reference_singleton": value is self.UNDEFINED,
                "attributes": self.encode(vars(value), label + ".attributes"),
            }
        if isinstance(value, dict):
            return {
                "type": name(value),
                "ordered_items": [
                    {
                        "key": self.encode(k, label + ".key"),
                        "value": self.encode(v, label + ".value"),
                    }
                    for k, v in value.items()
                ],
            }
        if type(value) in (list, tuple):
            return {"type": name(value), "items": [self.encode(v, label + ".item") for v in value]}
        if type(value) is self.np.ndarray:
            return {"type": name(value), "array": self.array(value, label)}
        raise TypeError((label, name(value)))

    def time(self, value, label):
        return {
            "type": name(value),
            "format": value.format,
            "scale": value.scale,
            "precision": value.precision,
            "in_subfmt": value.in_subfmt,
            "out_subfmt": value.out_subfmt,
            "shape": list(value.shape),
            "ndim": value.ndim,
            "writeable": value.writeable,
            "location": None
            if value.location is None
            else self.encode(value.location, label + ".location"),
            "jd1": self.array(value.jd1, label + ".jd1"),
            "jd2": self.array(value.jd2, label + ".jd2"),
            "mask": self.array(value.mask, label + ".mask"),
        }

    def table(self, table):
        columns = []
        for key in table.colnames:
            value = table[key]
            row = {
                "name": key,
                "type": name(value),
                "info": {
                    k: self.encode(getattr(value.info, k), key + "." + k)
                    for k in ("name", "description", "format", "meta")
                },
            }
            if isinstance(value, self.Time):
                row["time"] = self.time(value, key)
            else:
                data = value.value if isinstance(value, self.u.Quantity) else value
                unmasked, mask = self.get_data_and_mask(data)
                row["data"] = self.array(unmasked, key + ".data")
                row["mask"] = None if mask is None else self.array(mask, key + ".mask")
                row["unit"] = self.encode(value.unit, key + ".unit")
            columns.append(row)
        return {
            "type": name(table),
            "rows": len(table),
            "masked": bool(table.masked),
            "colnames": list(table.colnames),
            "meta": self.encode(table.meta, "meta"),
            "columns": columns,
            "arrays": self.rows,
        }

    def component(self, value, label):
        return {"type": name(value), "value": self.array(value, label), "arrays": self.rows}
