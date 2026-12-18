"""Compare the public packed methods just below, at and above the row limit."""

import gc
import hashlib
import warnings
from contextlib import nullcontext

import numpy as np
from astropy import units as u
from astropy.coordinates import CartesianRepresentation as C

import rastropy

MAX = 1 << 26
MATRIX = np.array([[0, 0, -1], [1, 0, 0], [0, 1, 0]])


def digest(a):
    return hashlib.sha256(memoryview(np.asarray(a)).cast("B")).digest()


def observe(rep, method, scoped):
    with (
        warnings.catch_warnings(record=True) as seen,
        rastropy.capture_dispatch() as calls,
        rastropy.accelerate_geometry(workers=3) if scoped else nullcontext(),
    ):
        warnings.simplefilter("always")
        result = rep.norm() if method == "norm" else rep.transform(MATRIX)
    assert not seen
    expected = "rust" if method == "transform" and rep.size <= MAX else "astropy"
    routes = [key[1] for key in calls if key[0].endswith("." + method)]
    assert routes == ([expected] if scoped else [])
    if method == "norm":
        data = result
        assert type(data) is u.Quantity and data.shape == rep.shape
    else:
        assert type(result) is C and result._xyz_axis == -1 and not result.differentials
        data = result._xyz
        assert data.shape == rep._xyz.shape
        assert all(np.shares_memory(part, data) for part in (result.x, result.y, result.z))
    assert not np.shares_memory(data, rep._xyz)
    assert data.flags.c_contiguous and data.flags.writeable and data.unit is u.m
    return (type(data), data.dtype, data.strides, data.flags.num, digest(data))


def check():
    if not __debug__:
        raise RuntimeError("Enable assertions")
    # Register lazy unit handlers outside the experiment.
    warmup = C([1.0, 2.0, 3.0] * u.m)
    warmup.transform(MATRIX)
    warmup.norm()
    # Sparse sentinels keep the input resident set small on Linux. Each
    # transform still allocates and hashes the entire 1.5 GiB output.
    xyz = np.zeros((MAX + 1, 3))
    xyz[::4096] = [-0.0, -(2.0**400), 2.0**-500]
    xyz[-3:] = [[-0.0, 1.0, -2.0], [np.nan, 4.0, 5.0], [6.0, 7.0, 8.0]]
    xyz.flags.writeable = False
    before = digest(xyz)
    for n in (MAX - 1, MAX, MAX + 1):
        rep = C(u.Quantity(xyz[:n], u.m, copy=False), xyz_axis=-1, copy=False)
        assert np.shares_memory(rep._xyz, xyz)
        for method in ("transform", "norm"):
            reference = observe(rep, method, False)
            gc.collect()
            assert observe(rep, method, True) == reference
            gc.collect()
            print(
                method, n, "Rust" if method == "transform" and n <= MAX else "delegated", flush=True
            )
    assert digest(xyz) == before


if __name__ == "__main__":
    check()
