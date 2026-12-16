"""Real Fermi LAT binary table benchmarks and an independent record decoder."""

import hashlib
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.table import Table

SOURCE = "d3454db4acd144c19da2a9c538e20f6b30bcd7f0766b62ad3fd3cf0fd93427b0"
SIZES = {"medium": 100_000, "large": 1_000_000, "super": 3_776_789}
SELECTED = {"medium": 43_950, "large": 518_747, "super": 1_902_893}
OFFSET = 20160
WIDTH = 98
FLAGS = ("EVENT_CLASS", "EVENT_TYPE")


def require(valid, message):
    if not valid:
        raise ValueError(message)


def checksum(path):
    with path.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def prepare(source, out, tier):
    """Create physical row prefixes before timing. Astropy only sees the requested rows."""
    require(checksum(source) == SOURCE, "not the pinned LAT week 448 product")
    n = SIZES[tier]
    if tier == "super":
        return source
    dest = out / f"{tier}.fits"
    with source.open("rb") as file, dest.open("xb") as target:
        header = bytearray(file.read(OFFSET))
        require(header[3200:3230] == b"NAXIS2  =              3776789", "row count")
        header[3210:3230] = f"{n:20d}".encode()
        require(header[7200:7208] == b"CHECKSUM" and header[7280:7288] == b"DATASUM ", "checksums")
        header[7200:7360] = b" " * 160
        target.write(header)
        remaining = n * WIDTH
        while remaining:
            block = file.read(min(remaining, 1024 * 1024))
            require(block, "short record")
            target.write(block)
            remaining -= len(block)
        target.write(bytes((-n * WIDTH) % 2880))
    return dest


def digest(a):
    return hashlib.sha256(memoryview(np.ascontiguousarray(a)).cast("B")).hexdigest()


def raw_fields(path, tier):
    """Decode the pinned byte offsets without using FITS_rec or the example's selection."""
    n = SIZES[tier]
    raw = np.memmap(path, mode="r", offset=OFFSET, shape=(n, WIDTH), dtype="u1")
    keep = ((raw[:, 63] & 128) != 0) & ((raw[:, 67] & 1) != 0)
    require(keep.sum() == SELECTED[tier], "selected events")
    chosen = raw[keep]
    full, subset = {}, {}
    for key, start, size in [
        ("RUN_ID", 48, 4),
        ("EVENT_ID", 44, 4),
        ("TIME", 36, 8),
        ("ENERGY", 0, 4),
        ("EVENT_CLASS", 60, 4),
        ("EVENT_TYPE", 64, 4),
    ]:
        source = raw[:, start : start + size]
        selected = chosen[:, start : start + size]
        if key in FLAGS:
            full[key] = digest(np.unpackbits(source, axis=1, bitorder="big"))
            subset[key] = digest(np.unpackbits(selected, axis=1, bitorder="big"))
        else:
            full[key] = digest(source)
            subset[key] = digest(selected)
    # The six output fields are adjacent in this exact order in the new table.
    output = np.concatenate(
        [chosen[:, 48:52], chosen[:, 44:48], chosen[:, 36:44], chosen[:, 0:4], chosen[:, 60:68]],
        axis=1,
    )
    return dict(full=full, subset=subset, payload=digest(output))


def array_state(a):
    return dict(
        kind=type(a).__name__,
        dtype=a.dtype.str,
        shape=list(a.shape),
        strides=list(a.strides),
        flags=a.flags.num,
        unit=str(getattr(a, "unit", None)),
        sha256=digest(a),
    )


def observe(data, target, tier, truth):
    """Check all read columns, or the selection plus the serialized binary table."""
    product = target is not None
    keys = "subset" if product else "full"
    n = (SELECTED if product else SIZES)[tier]
    state = {}
    if not product:
        require(type(data) is Table and len(data.colnames) == 23 and len(data) == n, "table shape")
        require(len(data.meta["HISTORY"]) == 52 and str(data["ENERGY"].unit) == "MeV", "metadata")
        state.update(names=data.colnames, meta=hashlib.sha256(repr(data.meta).encode()).hexdigest())
    else:
        require(tuple(data) == ("RUN_ID", "EVENT_ID", "TIME", "ENERGY", *FLAGS), "product fields")
    columns = {key: array_state(data[key]) for key in (data if product else data.colnames)}
    for key, h in truth[keys].items():
        require(columns[key]["sha256"] == h, f"wrong values in {key}")
    for key in FLAGS:
        a = data[key]
        require(
            a.dtype == np.dtype(bool) and a.shape == (n, 32) and a.flags.writeable, "logical array"
        )
    state["columns"] = columns
    if product:
        with fits.open(target, memmap=True) as hdus:
            ext = hdus[1]
            info = hdus.fileinfo(1)
            require(
                len(hdus) == 2
                and ext.name == "EVENTS"
                and ext.header["NAXIS1"] == 28
                and ext.header["NAXIS2"] == n,
                "product shape",
            )
            require(
                list(ext.columns.formats) == ["J", "J", "D", "E", "32X", "32X"], "product schema"
            )
            require(ext.header["TUNIT3"] == "s" and ext.header["TUNIT4"] == "MeV", "product units")
            start = info["datLoc"]
        with Path(target).open("rb") as f:
            f.seek(start)
            require(hashlib.sha256(f.read(n * 28)).hexdigest() == truth["payload"], "stored rows")
            require(f.read() == bytes((-n * 28) % 2880), "file padding")
        state.update(file=checksum(target), size=target.stat().st_size)
    return state
