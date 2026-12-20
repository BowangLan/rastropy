"""Derive each field digest from FITS cards and bytes without invoking a FITS reader."""

import hashlib
import re
import sys
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.development367.study import TRIALS

DTYPES = dict(B="|u1", I=">i2", J=">i4", K=">i8", E=">f4", D=">f8")


def source_info(folder, case):
    source = folder / case.filename
    require(source.stat().st_size == case.size, "file size")
    with source.open("rb") as stream:
        require(hashlib.file_digest(stream, "sha256").hexdigest() == case.checksum, "file digest")
    return case.inputs


def fields(path, case):
    with path.open("rb") as f:
        f.seek(case.header)
        cards = f.read(case.start - case.header).decode("ascii")
    selected = {}
    for idx in range(0, len(cards), 80):
        card = cards[idx : idx + 80]
        key = card[:8].strip()
        if key == "END":
            break
        require(not key.startswith(("TSCAL", "TZERO", "TDIM", "TNULL")), "unexpected conversion")
        if key.startswith(("TFORM", "TTYPE")) or key in ("XTENSION", "NAXIS1", "NAXIS2", "TFIELDS"):
            require(card[8:10] == "= " and key not in selected, "ambiguous card")
            selected[key] = card[10:].split("/", 1)[0].strip().strip("'").rstrip()
    else:
        raise ValueError("no END card")
    require(selected["XTENSION"] == "BINTABLE", "extension")
    require(
        int(selected["NAXIS1"]) == case.stride and int(selected["NAXIS2"]) == case.rows, "shape"
    )
    require(int(selected["TFIELDS"]) == case.fields, "columns")
    offset = 0
    result = []
    for i in range(1, case.fields + 1):
        fmt = selected[f"TFORM{i}"]
        match = re.fullmatch(r"([0-9]*)([BIJKEDA])", fmt)
        require(match is not None, "unknown format")
        count, kind = int(match[1] or 1), match[2]
        name = selected[f"TTYPE{i}"]
        dtype = f"|S{count}" if kind == "A" else DTYPES[kind]
        width = count if kind == "A" else count * np.dtype(dtype).itemsize
        shape = [case.rows] if kind == "A" or count == 1 else [case.rows, count]
        result.append(
            dict(name=name, fmt=fmt, dtype=dtype, shape=shape, width=width, offset=offset)
        )
        offset += width
    require(offset == case.stride and len({c["name"] for c in result}) == len(result), "coverage")
    return result


def reference(folder, case):
    inputs = source_info(folder, case)
    path = folder / case.filename
    columns = fields(path, case)
    raw = {f["name"]: hashlib.sha256() for f in columns}
    decoded = {f["name"]: hashlib.sha256() for f in columns if f["fmt"].endswith("A")}
    require(len(decoded) == case.strings, "text columns")
    # Read complete blocks once. The position in the header determines each
    # field's byte range, independent of FITS_rec and the record gather.
    with path.open("rb") as f:
        f.seek(case.start)
        for i in range(0, case.rows, 8192):
            n = min(case.rows - i, 8192)
            chunk = np.frombuffer(f.read(n * case.stride), dtype="u1").reshape(n, case.stride)
            for field in columns:
                name, lo, width = (field[k] for k in ("name", "offset", "width"))
                cell = chunk[:, lo : lo + width].tobytes()
                raw[name].update(cell)
                if name in decoded:
                    require(cell.isascii(), "non-ASCII payload")
                    # ASCII widens to one little-endian code point per byte,
                    # including blanks and zero padding. No string accessor.
                    decoded[name].update(np.frombuffer(cell, "u1").astype("<u4"))
    for field in columns:
        name = field["name"]
        field["storage"] = raw[name].hexdigest()
        field["table"] = decoded[name].hexdigest() if name in decoded else field["storage"]
    return dict(inputs=inputs, columns=columns)


if __name__ == "__main__":
    for tier, case in TRIALS.items():
        print(canonical({tier: reference(Path(sys.argv[1]), case)}).decode(), flush=True)
