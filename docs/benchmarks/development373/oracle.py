"""Derive image hashes and both saved FITS files without importing Astropy or Rastropy."""

import json
import math
import sys
from hashlib import sha256
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development370.inputs import get, rows
from docs.benchmarks.development373.inputs import identity, names
from docs.benchmarks.development373.tasks import GROUPS, TASKS

BLOCK = 2880


def padded(n):
    return ((n + BLOCK - 1) // BLOCK) * BLOCK


def plane(path, ext, scaled=False):
    with path.open("rb") as f:
        start = 0
        for i in range(ext + 1):
            f.seek(start)
            prefix = f.read(16 * BLOCK)
            cards, n = rows(prefix, 0)
            if i:
                require(get(cards, "XTENSION") == "IMAGE", "expected image")
                require(
                    get(cards, "PCOUNT", int) == 0 and get(cards, "GCOUNT", int) == 1, "simple HDU"
                )
            dims = [get(cards, f"NAXIS{j + 1}", int) for j in range(get(cards, "NAXIS", int))]
            pixel = get(cards, "BITPIX", int)
            count = math.prod(dims) if dims else 0
            length = count * (abs(pixel) // 8)
            offset = start + n
            start = offset + padded(length)
        require(
            len(dims) == 2 and pixel in (-32, 16) and start <= path.stat().st_size, "selected frame"
        )
        f.seek(offset)
        raw = f.read(length)
        require(len(raw) == length, "pixels")
    h = dict(cards=len(cards), header=sha256(prefix[:n]).hexdigest())
    data = np.frombuffer(raw, ">f4" if pixel == -32 else ">i2").reshape(dims[::-1])
    if scaled:
        require(
            pixel == 16
            and get(cards, "BZERO", float) == 32768
            and get(cards, "BSCALE", float) == 1,
            "M13",
        )
        data = (data.astype("i4") + 32768).astype("<u2")
    else:
        require(not {k for k, _ in cards} & {"BSCALE", "BZERO", "BLANK"}, "unscaled")
    return data, h, offset


def saved(a):
    """Exact primary-HDU layout written by the two scripts."""
    require(a.ndim in (2, 3) and a.dtype.kind == "f", "output")
    lines = [
        "SIMPLE  =                    T / conforms to FITS standard",
        f"BITPIX  = {-a.itemsize * 8:20d} / array data type",
        f"NAXIS   = {a.ndim:20d} / number of array dimensions",
        *(f"NAXIS{i}  = {n:20d}" for i, n in enumerate(a.shape[::-1], 1)),
        "EXTEND  =                    T",
        "END",
    ]
    h = "".join(s.ljust(80) for s in lines).ljust(BLOCK).encode("ascii")
    raw = a.astype(a.dtype.newbyteorder(">")).tobytes().ljust(padded(a.nbytes), b"\0")
    return dict(bytes=len(h) + len(raw), sha256=sha256(h + raw).hexdigest())


def derive(directory):
    answers = {}
    for task in TASKS:
        group = GROUPS[task]
        paths = [directory / p for p in names(group)]
        if task == "flags":
            # The bit is in the low bit of the high byte of each big-endian word.
            answers[task] = [int((plane(p, 3)[0].view("u1")[:, ::2] & 1).sum()) for p in paths]
        elif task == "crop":
            cube = np.empty((10, 64, 64), dtype=">f4")
            for i, p in enumerate(paths):
                data = plane(p, 1)[0]
                require(data.shape == (2078, 2136), "TESS")
                cube[i] = data[1007:1071, 1036:1100]
            answers[task] = saved(cube)
        elif task == "stack":
            # An exact sum of five unsigned 16-bit images fits in a signed int32.
            accum = np.zeros((1040, 1392), "i4")
            for p in paths:
                accum += plane(p, 0, True)[0]
            answers[task] = saved(accum.astype("f8"))
        else:
            work = (
                [(paths[0], 1), (paths[0], 4)]
                if task == "chips"
                else [(p, 0 if group in ("horse", "m13") else 1) for p in paths]
            )
            records = answers[task] = []
            for path, ext in work:
                data, header, off = plane(path, ext, group == "m13")
                mapping = None if task in ("m13", "tess_copy") else [off, path.stat().st_size]
                record = dict(
                    shape=data.shape,
                    dtype=data.dtype.str,
                    storage=mapping,
                    sha256=sha256(data).hexdigest(),
                )
                if task.endswith("_headers"):
                    record.update(header)
                records.append(record)
    return dict(inputs=identity(directory, full=True), answers=answers)


if __name__ == "__main__":
    print(json.dumps(derive(Path(sys.argv[1])), sort_keys=True, indent=2))
