"""Check returned data, array ownership, headers and failures in the bundled FITS archive."""

import mmap
from hashlib import sha256
from pathlib import Path

import astropy
import numpy as np
from astropy.io import fits
from astropy.utils import data

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development370.observations import capture, snapshot

ORIGINAL = fits.getdata


def array_state(array):
    result = []
    while isinstance(array, np.ndarray):
        raw = array.tobytes() if not array.dtype.hasobject else repr(array.tolist()).encode()
        result.append(
            (
                type(array),
                array.dtype,
                array.shape,
                array.strides,
                array.flags.num,
                sha256(raw).hexdigest(),
            )
        )
        array = array.base
    result.append(type(array))
    if isinstance(array, mmap.mmap):
        result.append((array.tell(), len(array), array.closed))
    return result


def observe(fn, path, args, options):
    result = fn(path, *args, **options)
    if type(result) is tuple:
        pixels, header = result
        return array_state(pixels), snapshot(header), header.tostring(), snapshot(header)
    return array_state(result)


def check():
    data.conf.allow_internet = False
    files = sorted(Path(astropy.__file__).resolve().parent.rglob("*.fits"))
    require(files, "Astropy fixtures")
    errors = warnings = calls = 0
    with rt.capture_dispatch() as routes, rt.accelerate_fits_getdata():
        require(fits.getdata is not ORIGINAL, "activation")
        for path in files:
            for args, kw in (
                ((), {}),
                ((), dict(header=True, memmap=False)),
                ((0,), dict(header=True)),
                ((1,), dict(memmap=True)),
                ((), dict(ext=2, header=True)),
            ):

                def visit(fn, args=args, kw=kw, path=path):
                    return capture(lambda: observe(fn, path, args, kw))

                stock, scoped = visit(ORIGINAL), visit(fits.getdata)
                require(stock == scoped, (path.name, args, kw))
                errors += int(stock[0][0] == "error")
                warnings += len(stock[1])
                calls += 1
    require(fits.getdata is ORIGINAL and sum(routes.values()) == calls, "calls")
    require(
        any(k[1] == "rust" for k in routes) and any(k[1] == "astropy" for k in routes), "both paths"
    )
    print(
        len(files),
        "files,",
        calls,
        "calls,",
        errors,
        "exceptions,",
        warnings,
        "warnings",
        dict(routes),
    )


if __name__ == "__main__":
    check()
