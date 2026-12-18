"""Exhaust short words via the release binding, with no use of the Rust fold as oracle."""

import itertools

import numpy as np

from rastropy import _native


def check(dtype, reducer):
    # Separately include each sign of zero, all-missing words and duplicate extrema.
    checked = 0
    for sign in (0.0, -0.0):
        for width in range(1, 8):
            alphabet = [np.nan, -2.5, sign, 4.75, 13.0]
            words = np.array(list(itertools.product(alphabet, repeat=width)), dtype=dtype)
            assert np.isnan(words[0]).all()
            for op, oracle in (("nanmin", np.min), ("nanmax", np.max)):
                assert reducer(words.ravel(), np.arange(0, words.size, width), op) is None
                x = words[1:]
                starts = np.arange(0, x.size, width, dtype=np.intp)
                before = x.tobytes()
                result, empty = reducer(x.ravel(), starts, op)
                replacement = np.inf if op == "nanmin" else -np.inf
                ref = oracle(np.where(np.isnan(x), dtype(replacement), x), axis=1)
                assert not len(empty) and x.tobytes() == before
                assert result.dtype == ref.dtype and result.shape == ref.shape
                assert result.tobytes() == ref.tobytes()
                checked += len(x)
    for bound in ([1e-30, 1e30] if dtype is np.float32 else [1e-100, 1e100]):
        for op in ("nanmin", "nanmax"):
            x = np.array([bound, -bound, np.nan], dtype=dtype)
            starts = np.array([0], dtype=np.intp)
            assert reducer(x, starts, op)[0][0] == dtype(-bound if op == "nanmin" else bound)
            direction = 0 if bound < 1 else np.inf
            x[-1] = np.nextafter(dtype(bound), dtype(direction))
            assert reducer(x, starts, op) is None
    return checked


if __name__ == "__main__":
    if not __debug__ or not _native.short_stack_fp_supported():
        raise RuntimeError("Enable assertions and use a supported floating environment")
    for dtype, reducer in (
        (np.float32, _native.segmented_nan_reduce_f32),
        (np.float64, _native.segmented_nan_reduce_f64),
    ):
        print(dtype.__name__, check(dtype, reducer), "nonempty extrema")
