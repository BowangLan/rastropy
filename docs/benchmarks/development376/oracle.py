"""Build the expected output directly from pinned file bytes without Astropy or Rastropy."""

import json
import sys
from hashlib import sha256
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development370.inputs import get, rows
from docs.benchmarks.development373.oracle import BLOCK, padded, plane, saved
from docs.benchmarks.development374.oracle import unsigned_flags
from docs.benchmarks.development376.tasks import (
    ALL,
    BIAS,
    HEADERS,
    JWST,
    M13,
    TASKS,
    identity,
)


def quality_header(path):
    with path.open("rb") as f:
        offset = 0
        for i in range(4):
            f.seek(offset)
            prefix = f.read(16 * BLOCK)
            cards, size = rows(prefix, 0)
            offset += size
            if i in (1, 2):
                offset += padded(2048 * 64 * 4)
        require(get(cards, "EXTNAME") == "DQ" and offset == 1085760, "quality plane")
        f.seek(offset)
        raw = f.read(2048 * 64 * 4)
    # In storage order the low bit is in the fourth byte of each signed word.
    count = sum(c & 1 for c in raw[3::4])
    return dict(cards=len(cards), header=sha256(prefix[:size]).hexdigest()), count


def record(a, storage=None):
    return dict(shape=a.shape, dtype=a.dtype.str, storage=storage, sha256=sha256(a).hexdigest())


def reference(folder):
    inputs = identity(folder)
    m13 = np.zeros((1040, 1392), dtype="i4")
    biases = np.zeros((4128, 2080), dtype="i4")
    images = {}
    headers = {}
    counts, five, levels = [], [], []
    for k in (*M13, *ALL):
        a, headers[k], _ = plane(folder / k, 0, True)
        images[k] = record(a)
        if k in M13:
            m13 += a
        else:
            if k in BIAS:
                biases += a
            values = a.ravel()
            bounds = np.flatnonzero(np.bincount(values, minlength=65536))
            total = int(values.sum(dtype=np.int64))
            levels.append((int(bounds[0]), int(bounds[-1]), total / values.size))
    for k in JWST:
        path = folder / k
        headers[k], count = quality_header(path)
        counts.append(count)
        images[k] = record(unsigned_flags(path))
        for i in range(1, 6):
            if i == 3:
                five.append(images[k])
            else:
                a, _, offset = plane(path, i)
                five.append(record(a, [offset, inputs[k]["bytes"]]))
    answers = dict(
        stack=saved(m13.astype("f8")),
        mean6=saved(biases.astype("f8") / len(BIAS)),
        flags=counts,
        qc24=levels,
        jwst_five=five,
    )
    for task, spec in TASKS.items():
        if task not in answers:
            answers[task] = [
                (images[k] | headers[k] if task in HEADERS else images[k]) for k in spec.paths
            ]
    require("astropy" not in sys.modules and "rastropy" not in sys.modules, "independent reference")
    return dict(inputs=inputs, answers=answers)


if __name__ == "__main__":
    print(json.dumps(reference(Path(sys.argv[1])), sort_keys=True, indent=2))
