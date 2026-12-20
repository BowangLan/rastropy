"""Check output bytes and whether each call pattern retained the right file backing."""

from hashlib import sha256

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development373.outcome import inspect
from docs.benchmarks.development373.outcome import projection as single
from docs.benchmarks.development374.tasks import CALLS, HEADERS, REGIONS, TASKS
from examples.fits_open_images import crop_cube, flag_counts, planes, sum_frames

JOBS = {"crop": crop_cube, "stack": sum_frames}


def action(tier, paths, target, separate):
    if tier in JOBS:
        return JOBS[tier](paths, target, separate=separate)
    if tier == "flags":
        return flag_counts(paths, separate=separate)
    return planes(
        paths,
        TASKS[tier].indices,
        separate=separate,
        headers=tier in HEADERS,
        copy=tier == "tess_copy",
    )


def projection(tier, result, target, separate):
    if tier not in REGIONS:
        return single(tier, result, target)
    require(not target.exists(), "unexpected file")
    require(type(result) is list and len(result) == CALLS[tier], "all frames")
    n = len(TASKS[tier].indices)
    seen = set()
    mapped = {}
    answer = []
    for k, a in enumerate(result):
        require(type(a) is np.ndarray and id(a) not in seen, "distinct plain arrays")
        seen.add(id(a))
        if tier == "jwst_five" and k % n == 2:
            require(
                a.dtype.str == "<u4"
                and a.flags.owndata
                and a.flags.writeable
                and a.base is None
                and a.flags.c_contiguous
                and a.flags.aligned
                and a.strides == (8192, 4),
                "decoded flags",
            )
            record = dict(
                dtype=a.dtype.str, shape=a.shape, storage=None, sha256=sha256(a).hexdigest()
            )
        else:
            record = inspect(a, False, False)
            require(id(a.base) not in seen, "distinct raw views")
            seen.add(id(a.base))
            m = a.base.base
            # Each getdata call has its own mapping. For a single open the
            # mapping is per exposure. The views have disjoint pixel spans.
            group = k if separate else k // n
            if group not in mapped:
                require(id(m) not in seen, "independent mappings")
                seen.add(id(m))
                mapped[group] = (m, 0)
            prev, end = mapped[group]
            offset = record["storage"][0]
            require(prev is m and offset >= end, "same mapping, distinct spans")
            mapped[group] = (m, offset + a.nbytes)
        answer.append(record)
    return answer
