"""Check the seven input files without importing either FITS reader.

The parser is deliberately restricted to the byte layouts in tasks.py.
A matching digest is a precondition for each read.
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.development377.tasks import CATALOGS, HERE, check_file

CODES = {"E": ">f4", "D": ">f8", "B": "|u1", "I": ">i2", "J": ">i4", "K": ">i8"}
BLOCK = 8192


def schema(path, case):
    # Offsets are given in the manifest. Read just the selected header.
    with path.open("rb") as f:
        f.seek(case.header)
        header = f.read(case.start - case.header).decode("ascii")
    keys = {}
    for i in range(0, len(header), 80):
        card = header[i : i + 80]
        key = card[:8].strip()
        if key == "END":
            break
        require(not key.startswith(("TNULL", "TZERO", "TSCAL", "TDIM")), "conversion")
        if key.startswith(("TFORM", "TTYPE")) or key in (
            "TFIELDS",
            "NAXIS",
            "NAXIS1",
            "NAXIS2",
            "XTENSION",
            "GCOUNT",
            "PCOUNT",
            "EXTNAME",
        ):
            require(key not in keys and card[8:10] == "= ", "ambiguous column")
            keys[key] = card[10:].split("/")[0].strip().strip("'").rstrip()
    else:
        raise ValueError("missing END")
    require(keys["XTENSION"] == "BINTABLE" and int(keys["NAXIS"]) == 2, "table")
    for k, v in dict(
        TFIELDS=case.fields, NAXIS1=case.stride, NAXIS2=case.rows, GCOUNT=1, PCOUNT=0
    ).items():
        require(int(keys[k]) == v, k)
    if type(case.hdu) is str:
        require(keys["EXTNAME"] == case.hdu, "extension")
    columns = []
    start = 0
    for j in range(1, case.fields + 1):
        name, fmt = keys[f"TTYPE{j}"], keys[f"TFORM{j}"]
        m = re.fullmatch(r"([0-9]*)([BIJKEDALX])", fmt)
        require(m is not None, f"format {fmt}")
        kind, count = m[2], int(m[1] or 1)
        if kind == "A":
            dt = f"|S{count}"
            width = count
        elif kind in "LX":
            dt = "|b1"
            width = count if kind == "L" else (count + 7) // 8
        else:
            dt = CODES[kind]
            width = np.dtype(dt).itemsize * count
        sub = [] if kind == "A" or count == 1 else [count]
        columns.append(dict(name=name, code=kind, offset=start, width=width, dtype=dt, sub=sub))
        start += width
    names = {s["name"] for s in columns}
    require(len(names) == case.fields and start == case.stride, "field coverage")
    require({case.ra, case.dec} <= names, "sky positions")
    return columns


def numeric_missing(values):
    # Test the exponent and payload separately. Never compare a float
    # to itself or use the library that is being benchmarked.
    width = values.dtype.itemsize
    bits = values.view(f">u{width}")
    exp, frac = {4: (8, 23), 8: (11, 52)}[width]
    payload = (1 << frac) - 1
    exponent = ((1 << exp) - 1) << frac
    return ((bits & exponent) == exponent) & ((bits & payload) != 0)


def text_missing(raw):
    # Only the pinned files are in scope. Each name is either blank (NUL
    # or space padding) or has at least one printable non-space character.
    require(bool((raw <= 127).all()), "non-ASCII text")
    empty = ((raw == 0) | (raw == 32)).all(axis=1)
    require(bool((empty | ((raw > 32) & (raw < 127)).any(axis=1)).all()), "unexpected whitespace")
    return empty


def convert(raw, spec):
    if spec["code"] == "L":
        require(bool(((raw == 84) | (raw == 70)).all()), "logical input")
        return raw == 84
    require(spec["code"] == "X" and spec["sub"] == [32], "32X")
    # Low-order bits live in the last byte, independently of host endianness.
    return ((raw[:, :, None] >> np.arange(7, -1, -1, dtype="u1")) & 1).astype(bool)


def reference(folder, case):
    path = folder / case.filename
    check_file(path, case)
    columns = schema(path, case)
    payload = hashlib.sha256()
    hashes = {c["name"]: hashlib.sha256() for c in columns}
    missing = dict.fromkeys(hashes, 0)
    image = np.zeros((180, 360), dtype="i8")
    with path.open("rb") as stream:
        stream.seek(case.start)
        for i in range(0, case.rows, BLOCK):
            n = min(case.rows - i, BLOCK)
            block = np.frombuffer(stream.read(n * case.stride), dtype="u1").reshape(n, case.stride)
            payload.update(block)
            coords = {}
            for s in columns:
                name, code, offset = s["name"], s["code"], s["offset"]
                if code in "BIJK":
                    continue
                raw = block[:, offset : offset + s["width"]]
                if code in "LX":
                    hashes[name].update(convert(raw, s).tobytes())
                    continue
                if code == "A":
                    mask = text_missing(raw)
                else:
                    values = raw.copy().view(s["dtype"])
                    mask = numeric_missing(values)
                    if name in (case.ra, case.dec):
                        require(values.shape == (n, 1), "coordinate shape")
                        coords[name] = values.ravel().astype("f8")
                missing[name] += int(np.count_nonzero(mask))
                hashes[name].update(mask.tobytes())
            x, y = coords[case.ra], coords[case.dec]
            keep = np.isfinite(x) & np.isfinite(y) & (x != 360)
            # Histogram includes both endpoints of its final bin. Reject
            # longitude 360. Retain latitude 90 in the north polar row.
            grid, _, _ = np.histogram2d(
                y[keep], x[keep], bins=(180, 360), range=((-90, 90), (0, 360))
            )
            image += grid[:, ::-1].astype("i8")
    for s in columns:
        key = s["name"]
        if s["code"] in "LX":
            s["converted"] = hashes[key].hexdigest()
        if missing[key]:
            s["invalid"] = missing[key]
            s["mask"] = hashes[key].hexdigest()
    return dict(
        inputs=case.inputs,
        storage=payload.hexdigest(),
        columns=columns,
        sky=dict(count=int(image.sum()), pixels=hashlib.sha256(image.astype(">i8")).hexdigest()),
    )


def truth(tier):
    path = HERE / "reference.jsonl"
    key = tuple(CATALOGS).index(tier)
    return json.loads(path.read_bytes().splitlines()[key])[tier]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs", type=Path)
    parser.add_argument("--cases", choices=CATALOGS, nargs="+", default=list(CATALOGS))
    args = parser.parse_args()
    for tier in args.cases:
        result = reference(args.inputs, CATALOGS[tier])
        require(not {"astropy", "rastropy"}.intersection(sys.modules), "independent reader")
        print(canonical({tier: result}).decode(), flush=True)
