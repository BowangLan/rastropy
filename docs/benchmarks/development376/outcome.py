"""Time the user-facing operations. Check every returned array or file afterwards."""

from hashlib import sha256

import numpy as np
from astropy.io import fits

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development373.outcome import projection as saved
from docs.benchmarks.development374.outcome import projection as mixed
from docs.benchmarks.development376.tasks import CALLS, HEADERS, options
from examples.fits_image_reads import add_frames, images
from examples.fits_open_images import planes
from examples.unsigned_fits import levels, mean_bias, quality_counts


def action(tier, paths, target):
    if tier == "stack":
        return add_frames(paths, target)
    if tier == "mean6":
        return mean_bias(paths, target)
    if tier == "flags":
        return quality_counts(paths)
    if tier == "qc24":
        return levels(paths)
    if tier == "jwst_five":
        return planes(paths, (1, 2, 3, 4, 5), separate=True)
    return images(paths, **options(tier))


def projection(tier, result, target):
    if tier in ("stack", "mean6"):
        return saved("stack", result, target)
    if tier == "jwst_five":
        return mixed(tier, result, target, True)
    require(not target.exists(), "unexpected output")
    require(type(result) is list and len(result) == CALLS[tier], "result count")
    if tier == "flags":
        require(all(type(x) is int for x in result), "quality counts")
        return result
    if tier == "qc24":
        for item in result:
            require(type(item) is tuple and tuple(map(type, item)) == (int, int, float), "levels")
        return result
    seen = set()
    answer = []
    for item in result:
        h = None
        if tier in HEADERS:
            require(type(item) is tuple and len(item) == 2, "header pair")
            item, h = item
            require(type(h) is fits.Header and not h._modified, "unmodified header")
            require(id(h) not in seen and all(c._value is None for c in h._cards), "lazy cards")
            seen.add(id(h))
        require(type(item) is np.ndarray and id(item) not in seen, "independent array")
        seen.add(id(item))
        require(item.flags.writeable and item.flags.aligned and item.flags.c_contiguous, "flags")
        require(item.flags.owndata and item.base is None and item.dtype.isnative, "owned values")
        w = item.itemsize
        require(item.ndim == 2 and item.strides == (item.shape[1] * w, w), "array layout")
        record = dict(
            dtype=item.dtype.str, shape=item.shape, storage=None, sha256=sha256(item).hexdigest()
        )
        if h is not None:
            record.update(cards=len(h), header=sha256(h.tostring().encode("ascii")).hexdigest())
        answer.append(record)
    return answer
