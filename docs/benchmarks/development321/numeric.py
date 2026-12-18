"""Check native reductions on cancellation, rounding and partition boundaries."""

import hashlib
import json
import warnings

import numpy as np

from rastropy import _native

LENGTHS = [
    1,
    2,
    3,
    7,
    8,
    9,
    15,
    16,
    17,
    31,
    32,
    63,
    64,
    65,
    127,
    128,
    129,
    135,
    136,
    137,
    255,
    256,
    257,
    4095,
    4096,
]


def bank(dtype):
    rng = np.random.default_rng(3212026)
    bits = "u4" if dtype == "f4" else "u8"
    payload = np.array([0xFFC0ABCD if dtype == "f4" else 0xFFF800001234ABCD], bits).view(dtype)[0]
    for n in LENGTHS:
        for pattern in range(16):
            if pattern == 0:
                x = np.resize(np.array([-0.0, 0.0], dtype), n)
            elif pattern == 1:
                x = np.full(n, 0.1, dtype)
            elif pattern == 2:
                x = np.resize(np.array([2**45, 1, 2, -(2**45), 0.01, -1, 0.25], dtype), n)
            elif pattern == 3:
                x = np.full(n, 10.0, dtype)
                x[-1] = np.nextafter(x[0], np.array(0.0, dtype))
            else:
                x = np.ldexp(rng.uniform(-1, 1, n), rng.integers(-20, 42, n)).astype(dtype)
            if pattern % 4:
                x[rng.random(n) < (pattern % 4) * 0.25] = payload
                x[n // 2] = np.array(0.1, dtype)
            yield x


def sweep(dtype):
    fn = _native.segmented_nan_reduce_f32 if dtype == "f4" else _native.segmented_nan_reduce_f64
    groups = list(bank(dtype))
    x = np.concatenate(groups)
    starts = np.r_[0, np.cumsum(list(map(len, groups)))[:-1]].astype(np.intp)
    before = x.tobytes(), starts.tobytes()
    stats = dict(groups=len(groups), values=len(x), missing=int(np.isnan(x).sum()))
    for func in (np.nanstd, np.nanvar):
        reference = np.array([func(z) for z in groups])
        squeezed = np.array([func(z[~np.isnan(z)]) for z in groups])
        actual, empty = fn(x, starts, func.__name__)
        assert empty.size == 0 and actual.dtype == reference.dtype
        assert actual.tobytes() == reference.tobytes()
        assert before == (x.tobytes(), starts.tobytes())
        stats[func.__name__] = dict(
            sha256=hashlib.sha256(actual.tobytes()).hexdigest(),
            changed_by_compaction=int(np.count_nonzero(reference != squeezed)),
        )
    return stats


if __name__ == "__main__":
    if not __debug__ or not _native.short_stack_fp_supported() or np.__version__ != "2.5.5":
        raise RuntimeError("Use the pinned environment with assertions")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        print(json.dumps({dt: sweep(dt) for dt in ("f4", "f8")}, indent=2, sort_keys=True))
