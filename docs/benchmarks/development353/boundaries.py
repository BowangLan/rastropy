"""Hit both admission limits and a range of binary64 encodings with the public scope."""

import hashlib
import json
from pathlib import Path

import matplotlib
import numpy as np
from matplotlib.transforms import Bbox

import rastropy as rt
from docs.benchmarks.development275.schedule import require, sha


def examine():
    rows = []
    rng = np.random.default_rng(3532026)
    for n in (255, 256, 257, 8193, 2**20 + 1, 2**24, 2**24 + 1):
        points = np.empty((n, 2), dtype="f8")
        for start in range(0, n, 65536):
            piece = points[start : start + 65536]
            piece.view("u8")[:] = rng.bit_generator.random_raw(piece.shape)
        points.flags.writeable = False
        box = Bbox.from_extents(1.0, 0.0, -1.0, np.inf)
        before = hashlib.sha256(memoryview(points)).hexdigest()
        with np.errstate(all="raise"):
            expected = box.count_contains(points)
            with rt.capture_dispatch() as calls, rt.accelerate_plot_legends():
                actual = box.count_contains(points)
                require(
                    type(actual) is type(expected) is np.intp and actual == expected, "open edges"
                )
                require(np.geterr()["invalid"] == "raise", "errstate")
        require(before == hashlib.sha256(memoryview(points)).hexdigest(), "mutation")
        hit = calls["Bbox.count_contains", "rust", "open rectangle"]
        require(hit == int(256 <= n <= 2**24), "boundary dispatch")
        rows.append(dict(points=n, sha256=before, inside=int(actual), rust=hit))
        del piece, points
    return rows


if __name__ == "__main__":
    print(
        json.dumps(
            dict(
                rows=examine(),
                numpy=np.__version__,
                matplotlib=matplotlib.__version__,
                binary=sha(Path(rt._native.__file__)),
            ),
            indent=2,
            sort_keys=True,
        )
    )
