"""Exercise the logical-size and independent row limits with full Astropy arrays."""

import gc
import hashlib
import json
import sys
import warnings
from contextlib import nullcontext

import numpy as np
from astropy.io import fits
from astropy.io.fits import fitsrec

import rastropy
from benchmarks.fermi_flags import require

SHAPES = ((2**24, 15, True), (2**24, 16, True), (2**24, 17, False), (2**24 + 1, 8, False))


def digest(a):
    return hashlib.sha256(memoryview(a)).hexdigest()


def trial(rows, width, eligible):
    def one(fast):
        d = fits.FITS_rec.from_columns(
            [fits.Column(name="FLAGS", format=f"{width}X")], nrows=rows, fill=True
        )
        raw = np.recarray.field(d, "FLAGS")
        raw[:] = np.random.default_rng(width).integers(0, 256, raw.shape, dtype="u1")
        before = digest(raw)
        original = fitsrec._unwrapx, fitsrec._wrapx
        with (
            warnings.catch_warnings(record=True) as warnings_seen,
            rastropy.capture_dispatch() as calls,
            rastropy.accelerate_fits_bits() if fast else nullcontext(),
        ):
            warnings.simplefilter("always")
            flags = d["FLAGS"]
            require(digest(raw) == before and flags is d.field(0), "cache and source")
            require(
                flags.shape == (rows, width)
                and flags.dtype == np.dtype(bool)
                and flags.flags.owndata,
                "logical storage",
            )
            require(not np.shares_memory(raw, flags) and flags.flags.writeable, "ownership")
            for start in range(0, rows, 65536):
                sl = slice(start, start + 65536)
                expected = np.unpackbits(raw[sl], axis=1, bitorder="big", count=width)
                require(np.array_equal(flags[sl].view("u1"), expected), "bit read")
            read = digest(flags)
            flags[::257, -1] ^= True
            d._scale_back()
            require(d["FLAGS"] is flags and not warnings_seen, "writeback")
            for start in range(0, rows, 65536):
                sl = slice(start, start + 65536)
                expected = np.packbits(flags[sl], axis=1, bitorder="big")
                require(np.array_equal(raw[sl], expected), "bit write")
        require(original == (fitsrec._unwrapx, fitsrec._wrapx), "restoration")
        if fast:
            require(
                sum(calls.values()) == 2 and all((k[1] == "rust") == eligible for k in calls),
                "dispatch",
            )
        else:
            require(not calls, "stock")
        return dict(
            rows=rows,
            width=width,
            input=before,
            logical=read,
            output=digest(raw),
            strides=list(flags.strides),
            flags=flags.flags.num,
        )

    stock = one(False)
    gc.collect()
    require(stock == one(True), "different results")
    gc.collect()
    print(rows, width, eligible, "checked", file=sys.stderr, flush=True)
    return dict(**stock, accelerated=eligible)


if __name__ == "__main__":
    print(json.dumps([trial(*shape) for shape in SHAPES], sort_keys=True, indent=2))
