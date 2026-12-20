"""Calculate expected planes, mappings and full exports from original file bytes."""

import json
import sys
from hashlib import sha256
from pathlib import Path

import numpy as np

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development370.inputs import get, rows
from docs.benchmarks.development373.inputs import names
from docs.benchmarks.development373.oracle import BLOCK, derive, padded, plane
from docs.benchmarks.development374.tasks import REGIONS, TASKS


def unsigned_flags(path):
    """Decode the third NIRSpec extension in wider signed integers."""
    with path.open("rb") as f:
        at = 0
        for ext in range(4):
            f.seek(at)
            cards, used = rows(f.read(16 * BLOCK), 0)
            if not ext:
                require(get(cards, "NAXIS", int) == 0, "empty JWST primary")
                at += used
                continue
            require(
                get(cards, "XTENSION") == "IMAGE"
                and get(cards, "PCOUNT", int) == 0
                and get(cards, "GCOUNT", int) == 1,
                "extension type",
            )
            require(
                get(cards, "NAXIS", int) == 2
                and get(cards, "NAXIS1", int) == 2048
                and get(cards, "NAXIS2", int) == 64,
                "NIRSpec axes",
            )
            require(get(cards, "BITPIX", int) == (32 if ext == 3 else -32), "NIRSpec pixel type")
            offset = at + used
            size = 2048 * 64 * 4
            at = offset + padded(size)
        require(
            get(cards, "EXTNAME") == "DQ"
            and get(cards, "BSCALE", int) == 1
            and get(cards, "BZERO", int) == 2**31
            and at <= path.stat().st_size,
            "DQ scaling",
        )
        f.seek(offset)
        signed = np.frombuffer(f.read(size), ">i4").reshape(64, 2048)
    return (signed.astype("i8") + 2**31).astype("<u4")


def reference(directory):
    original = derive(directory)
    answers = {}
    for task, spec in TASKS.items():
        if task not in REGIONS:
            answers[task] = original["answers"][task]
            continue
        records = answers[task] = []
        for name in names(spec.group):
            path = directory / name
            for i in spec.indices:
                if spec.group == "jwst" and i == 3:
                    data = unsigned_flags(path)
                    storage = None
                else:
                    data, _, offset = plane(path, i)
                    storage = [offset, path.stat().st_size]
                records.append(
                    dict(
                        dtype=data.dtype.str,
                        shape=data.shape,
                        storage=storage,
                        sha256=sha256(data).hexdigest(),
                    )
                )
    require(answers["chips"] == original["answers"]["chips"], "ACS agreement")
    return dict(inputs=original["inputs"], answers=answers)


if __name__ == "__main__":
    print(json.dumps(reference(Path(sys.argv[1])), sort_keys=True, indent=2))
