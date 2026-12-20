"""Check admission edges against Astropy. The 3 GiB input uses virtual row padding."""

import gc
import hashlib
import mmap

import numpy as np
from astropy.table import Table

import rastropy as rt
from docs.benchmarks.development275.schedule import require

N = 16384
CASES = [
    (N, 4096, 4096, True),
    (N, 4097, 4097, False),
    (2**24, 8, 8, True),
    (2**24 + 1, 8, 8, False),
    (N, 8, 65536, True),
    (N, 8, 65537, False),
    (49151, 8, 65536, True),
    (49152, 8, 65536, True),
    (49153, 8, 65536, False),
]


def check(a, active, fast):
    with rt.capture_dispatch() as calls, rt.use_backend("auto" if active else "astropy"):
        t = Table(a)
    require(
        calls == ({("table.records", "rust", "column copies"): 1} if active and fast else {}),
        "unexpected dispatch",
    )
    require(t.colnames == list(a.dtype.names) and len(t) == len(a), "shape")
    combined = hashlib.sha256()
    for c in t.itercols():
        require(c.base.flags.owndata and c.base.base is None and c.flags.writeable, "owner")
        require(c.shape == (len(a),) and c.dtype == np.uint8 and c.strides == (1,), "layout")
        require(not np.shares_memory(a, c) and np.array_equal(c, a[c.name]), "payload")
        combined.update(c)
    t["x0"][0] = 66
    require(a["x0"][0] == 0, "source edit")
    return combined.hexdigest()


def sample(n, count, width, fast):
    dt = np.dtype(
        dict(
            names=[f"x{i}" for i in range(count)],
            formats=["u1"] * count,
            offsets=list(range(count)),
            itemsize=width,
        )
    )
    with mmap.mmap(-1, n * width, flags=mmap.MAP_PRIVATE | mmap.MAP_ANONYMOUS) as region:
        a = np.ndarray(n, dtype=dt, buffer=region)
        a["x0"] = np.arange(n, dtype="u1")
        a[f"x{count - 1}"] = 97
        original = check(a, False, fast)
        with rt.accelerate_table_records():
            result = check(a, True, fast)
        require(result == original, "reference digest")
        print(n, count, width, a.nbytes, "Rust" if fast else "Astropy", result, flush=True)
        del a
        gc.collect()


if __name__ == "__main__":
    for case in CASES:
        sample(*case)
