"""Probe every reduction size, and many clipped, masked and signed stamps."""

import sys
import warnings
from pathlib import Path

import numpy as np
from audit import local
from photutils import centroids
from study import TASKS, inputs

import rastropy as rt
from docs.benchmarks.development275.schedule import require, sha

reference = centroids.centroid_sources


def check(a, x, y, **kw):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        expected = reference(a, x, y, **kw)
        with rt.capture_dispatch() as calls, rt.accelerate_cutouts(photutils=True):
            out = centroids.centroid_sources(a, x, y, **kw)
    require(
        not seen and calls == {("photutils.centroid_sources", "rust", "center of mass"): 1},
        "warnings or dispatch " + str(calls),
    )
    require(out[0].base is out[1].base and out[0].base.flags.owndata, "owner")
    for v, w in zip(expected, out, strict=True):
        require(
            (v.dtype, v.shape, v.strides, v.flags.num, v.tobytes())
            == (w.dtype, w.shape, w.strides, w.flags.num, w.tobytes()),
            f"stamp {a.shape}",
        )


def sizes():
    rng = np.random.default_rng(3022026)
    for n in range(1, 4097):
        # With x = 1 + floor(n/2), ceil(x - n/2) = 1 for either parity.
        # An all-ones footprint admits even widths without changing the mask.
        x = 1 + n // 2
        a = rng.standard_normal((1, n + 2))
        a[:, ::17] *= 1e20
        check(a, x, 0, footprint=np.ones((1, n), bool))
    print("All 4096 stamp lengths matched", flush=True)
    a = rng.standard_normal((125, 123))
    npos = 0
    for side in (3, 5, 7, 9, 11, 13, 17, 21, 31, 57):
        for dtype in (np.float32, np.float64):
            for masked in (False, True):
                x = rng.uniform(0, 122, 257)
                y = rng.uniform(0, 124, 257)
                x[:5] = [0, 0.5, 122, np.nextafter(0.5, 0.0), np.nextafter(0.5, 1.0)]
                y[:5] = [124, 0, 0, 0.5, 0.5]
                m = (rng.random(a.shape) < 0.1) if masked else None
                if masked:
                    m[np.ceil(y - 0.5).astype(int), np.ceil(x - 0.5).astype(int)] = False
                check(a.astype(dtype), x, y, box_size=side, mask=m)
                npos += len(x)
    print(npos, "random and edge positions matched")


def measured(folder):
    from run import setup, visit

    targets = local()
    require(all(sha(folder / n) == h for n, h in inputs("series").items()), "inputs")
    for task in TASKS:
        paths = [folder / n for n in inputs(task)]
        obs, _ = visit(task, paths, setup(task, paths), "current", True)
        # Compare through canonical JSON because the live shapes are tuples.
        from study import digest

        require(digest(obs) == digest(targets[task]), "measured " + task)
        print(task, "reproduced", flush=True)


if __name__ == "__main__":
    if sys.argv[1:]:
        measured(Path(sys.argv[1]))
    else:
        sizes()
