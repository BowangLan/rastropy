"""Exercise the Rust path using raw fixed fields with independent known bytes."""

import gc
import hashlib
import tempfile
import warnings
import weakref
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from astropy.io import fits

import rastropy as rt
from docs.benchmarks.development275.schedule import require

WIDTH = dict(B=1, L=1, I=2, J=4, K=8, E=4, D=8, C=8, M=16, A=1)
ROUTE = ("fits.HDUList.close", "rust", "column copies")


def make(path, n, layout, rng):
    columns = [
        fits.Column(name=f"T{i}", format=f"{k}{letter}") for i, (k, letter) in enumerate(layout)
    ]
    hdu = fits.BinTableHDU.from_columns(columns, nrows=n)
    hdu.writeto(path)
    widths = [WIDTH[letter] * k for k, letter in layout]
    stride = sum(widths)
    with fits.open(path) as hdus:
        require(hdus[1].header["NAXIS1"] == stride, "row width")
        start = hdus[1].fileinfo()["datLoc"]
    # Keep arbitrary bit patterns, including floating point NaNs and raw
    # string padding. Only access these unconverted fields as storage.
    raw = rng.integers(256, size=(n, stride), dtype="u1")
    with path.open("r+b") as out:
        out.seek(start)
        out.write(raw)
    boundaries = np.cumsum([0, *widths])
    return [raw[:, a:b].tobytes() for a, b in zip(boundaries[:-1], boundaries[1:], strict=True)]


def observe(path, mode, enabled, expected):
    with (
        rt.capture_dispatch() as calls,
        rt.accelerate_fits_close() if enabled else nullcontext(),
        warnings.catch_warnings(record=True) as notes,
    ):
        warnings.simplefilter("always")
        with fits.open(path, mode=mode, memmap=True) as hdus:
            hdu = hdus[1]
            record = hdu.data
            fields = hdu.columns
            watcher = weakref.ref(record)
            start = [c.array for c in fields]
            del record
        require(watcher() is None, "record retention")
        require(not notes and calls == ({ROUTE: 1} if enabled else {}), "warnings or route")
        end = [c.array for c in fields]
        require(len(set(map(id, end))) == len(fields), "independent owners")
        result = []
        for a, b, raw in zip(start, end, expected, strict=True):
            require(type(b) is np.ndarray and b.flags.owndata and b.base is None, "owner")
            require(
                a.shape == b.shape and a.dtype == b.dtype and not np.shares_memory(a, b), "view"
            )
            require(a.tobytes() == raw == b.tobytes(), "raw field")
            result.append((b.dtype, b.shape, b.strides, b.flags.num))
        refs = [weakref.ref(o) for o in (hdu, fields, fields[0], end[0])]
        del hdus, hdu, fields, start, end, a, b
        require(all(r() is None for r in refs), "retention before cyclic collection")
    return result


def main():
    rng = np.random.default_rng(3642026)
    digest = hashlib.sha256()
    total = rows = count = 0
    enabled = gc.isenabled()
    gc.disable()
    try:
        with tempfile.TemporaryDirectory() as folder:
            for i in range(16):
                n = 16384 + (0, 1, 63, 64, 65, 257, 511, 4097)[i % 8]
                layout = [(1, letter) for letter in WIDTH]
                layout.extend([(3, "E"), (7, "A"), (2, "D"), (1 + i, "B")])
                for _ in range(i):
                    letter = rng.choice(list(WIDTH))
                    if letter != "L":
                        layout.append((int(rng.integers(1, 7)), letter))
                rng.shuffle(layout)
                path = Path(folder) / f"table-{i}.fits"
                fields = make(path, n, layout, rng)
                mode = "denywrite" if i % 2 else "readonly"
                stock = observe(path, mode, False, fields)
                require(stock == observe(path, mode, True, fields), "post-close layout")
                for field in fields:
                    digest.update(field)
                    total += len(field)
                count += len(fields)
                rows += n
    finally:
        if enabled:
            gc.enable()
    print(f"16 layouts, {count} fields, {rows:,} rows and {total:,} bytes per path")
    print("SHA-256", digest.hexdigest())


if __name__ == "__main__":
    main()
