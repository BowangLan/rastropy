"""Time only the public tasks, then verify arrays, files and backing stores."""

import hashlib
import mmap

import numpy as np
from astropy.io import fits

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development373.tasks import CALLS, options
from examples.fits_image_reads import add_frames, crop_cube, flag_counts, images, science_chips


def action(task, paths, target):
    if task == "chips":
        return science_chips(paths[0])
    if task == "flags":
        return flag_counts(paths)
    if task == "crop":
        return crop_cube(paths, target)
    if task == "stack":
        return add_frames(paths, target)
    return images(paths, **options(task))


def inspect(a, owned, copied):
    require(type(a) is np.ndarray and a.ndim == 2 and a.flags.c_contiguous, "C image")
    require(a.flags.writeable and a.flags.aligned and a.flags.owndata == owned, "array flags")
    require(a.strides == (a.shape[1] * a.itemsize, a.itemsize), "strides")
    storage = None
    if owned:
        require(a.base is None and a.dtype.str == "<u2", "unsigned image")
    else:
        raw = a.base
        require(type(raw) is np.ndarray and raw.dtype == a.dtype.newbyteorder("="), "native base")
        require(raw.flags.c_contiguous and raw.flags.writeable and raw.flags.aligned, "base flags")
        require(raw.ctypes.data == a.ctypes.data and raw.nbytes == a.nbytes, "same buffer")
        if copied:
            require(
                raw.shape == (a.size,) and raw.flags.owndata and raw.base is None, "private copy"
            )
        else:
            require(
                raw.shape == a.shape and raw.strides == a.strides and not raw.flags.owndata,
                "mapped base",
            )
            m = raw.base
            require(type(m) is mmap.mmap and not m.closed and m.tell() == 0, "mapping")
            require(m.size() == len(m), "whole mapping")
            start = np.frombuffer(m, dtype="u1", count=1).ctypes.data
            storage = [a.ctypes.data - start, len(m)]
    return dict(
        shape=a.shape, dtype=a.dtype.str, storage=storage, sha256=hashlib.sha256(a).hexdigest()
    )


def projection(task, result, target):
    if task in ("crop", "stack"):
        require(result is None and target.is_file(), "new file")
        with target.open("rb") as f:
            out = dict(
                bytes=target.stat().st_size, sha256=hashlib.file_digest(f, "sha256").hexdigest()
            )
        target.unlink()
        return out
    require(not target.exists(), "unexpected output")
    require(
        type(result) is (tuple if task == "chips" else list) and len(result) == CALLS[task],
        "container",
    )
    if task == "flags":
        require(all(type(x) is int for x in result), "count")
        return result
    seen = set()
    answer = []
    for item in result:
        h = None
        if task.endswith("_headers"):
            require(type(item) is tuple and len(item) == 2, "header return")
            item, h = item
            require(type(h) is fits.Header and not h._modified, "unmodified Header")
            require(id(h) not in seen and all(c._value is None for c in h._cards), "lazy cards")
            seen.add(id(h))
        record = inspect(item, task == "m13", task == "tess_copy")
        for obj in (item, item.base, getattr(item.base, "base", None)):
            if obj is not None:
                require(id(obj) not in seen, "aliased result")
                seen.add(id(obj))
        if h is not None:
            record.update(
                cards=len(h), header=hashlib.sha256(h.tostring().encode("ascii")).hexdigest()
            )
        answer.append(record)
    return answer
