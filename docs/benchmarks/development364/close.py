"""An additional clock for HDUList.close, outside the complete example."""

import time
import weakref

import numpy as np
from astropy.io import fits

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import digest
from docs.benchmarks.development363.stage import DATA
from docs.benchmarks.development364.storage import DIMS, TYPE

WALL = time.perf_counter_ns
CPU = time.process_time_ns


def observe(path, fields, expected):
    hdus = fits.open(path, memmap=True)
    hdu = hdus["SC_DATA"]
    src = hdu._file
    n = DATA[path.name]["rows"]
    watch = weakref.ref(hdu.data)
    columns = hdu.columns
    require(type(columns) is fits.ColDefs and len(hdu.data) == n, "record")
    require(not src.closed and src._mmap is not None and watch() is hdu.data, "mapped")
    # Touch each page in the data span outside the isolated clock. No
    # record or ndarray reference escapes the expression into the close.
    np.asarray(hdu.data).view("u1")[::4096].sum()
    np.asarray(hdu.data).view("u1")[-1].item()
    initial = list(map(id, columns))
    cpu, start = CPU(), WALL()
    result = hdus.close()
    elapsed = dict(wall=WALL() - start, cpu=CPU() - cpu)
    require(result is None and src.closed and src._mmap is None, "file release")
    require(watch() is None and "data" not in vars(hdu), "record release")
    require(hdu.columns is columns and list(map(id, columns)) == initial, "definitions")
    ranges = []
    hashes = []
    for c, (name, fmt, unit, a, b) in zip(columns, fields, strict=True):
        require(type(c) is fits.Column and c._parent_fits_rec is None, "column")
        require([c.name, str(c.format), c.unit] == [name, fmt, unit], "field metadata")
        x = c.array
        require(type(x) is np.ndarray and x.base is None and x.flags.owndata, "owner")
        dims = DIMS.get(fmt, ())
        require(x.shape == (n, *dims) and x.dtype.str == TYPE[fmt], "type")
        require(x.strides == ((b - a, x.itemsize) if dims else (b - a,)), "strides")
        require(x.nbytes == (b - a) * n and x.flags.num == (1285 if dims else 1287), "layout")
        start = x.__array_interface__["data"][0]
        ranges.append((start, start + x.nbytes))
        hashes.append(digest(x))
    ranges.sort()
    require(all(a[1] <= b[0] for a, b in zip(ranges, ranges[1:], strict=False)), "disjoint")
    require(hashes == expected, "retained field bytes")
    return elapsed, hashes
