"""Reproducible mixed-exponent corpus against the actual NumPy reduceat oracle.

These finite tests strengthen empirical validation; they do not prove all input
words or full floating-point/environment/allocator state equivalent.
"""

import random

import numpy as np
import pytest

from rastropy import _native


@pytest.mark.parametrize("dtype", ["<f4", ">f4", "<f8", ">f8"])
def test_mixed_exponent_unequal_partitions_match_numpy_words(dtype):
    width = np.dtype(dtype).itemsize
    rng = random.Random(20320261210 + width)
    order = "little" if dtype[0] == "<" else "big"
    lengths = [1, 2, 3, 7, 8, 9, 127, 128, 129, 130, 256, 257, 8192, 8193]
    starts = np.array([0] + list(np.cumsum(lengths)[:-1]), dtype=np.intp)
    size = sum(lengths)
    for trial in range(12):
        words = []
        for _ in range(size):
            sign = rng.getrandbits(1) << (width * 8 - 1)
            if width == 4:
                word = sign | (rng.randrange(28, 226) << 23) | rng.getrandbits(23)
            else:
                word = sign | (rng.randrange(692, 1354) << 52) | rng.getrandbits(52)
            choice = rng.randrange(32)
            if choice == 0:
                word = sign  # Both zero signs, without an arithmetic conversion.
            elif choice == 1:
                word = sign | (
                    0x7FC00000 | rng.getrandbits(22)
                    if width == 4
                    else 0x7FF8000000000000 | rng.getrandbits(51)
                )
            words.append(word.to_bytes(width, order))
        values = np.frombuffer(b"".join(words), dtype=dtype).copy()
        mask = None if trial % 3 == 0 else np.array(
            [bool(rng.randrange(7) == 0) for _ in range(size)], dtype=bool
        )
        before = values.tobytes(), starts.tobytes(), None if mask is None else mask.tobytes()
        missing = np.isnan(values)
        if mask is not None:
            missing |= mask
        filled = values.copy()
        filled[missing] = 0
        expected_sums = np.add.reduceat(filled, starts)
        expected_counts = np.add.reduceat(~missing, starts)
        actual = _native.default_nanmean_prepare(values, starts, mask)
        assert actual is not None, (dtype, trial)
        sums, counts, any_missing = actual
        assert sums.dtype == expected_sums.dtype
        assert counts.dtype == expected_counts.dtype == np.dtype(np.intp)
        assert sums.tobytes() == expected_sums.tobytes(), (dtype, trial)
        assert counts.tobytes() == expected_counts.tobytes(), (dtype, trial)
        assert type(any_missing) is bool and any_missing is bool(missing.any())
        after = values.tobytes(), starts.tobytes(), None if mask is None else mask.tobytes()
        assert after == before
