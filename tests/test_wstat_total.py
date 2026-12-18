"""Verify each masked observation sum independently of solver dispatch."""

import numpy as np
import pytest

from rastropy import _native


@pytest.mark.parametrize("width", [1, 2, 7, 8, 9, 127, 128, 129, 130, 259, 1023, 8192])
@pytest.mark.parametrize("rows", [1, 4, 17])
def test_total_preserves_mask_and_both_reduction_orders(width, rows):
    rng = np.random.default_rng(17 * width + rows)
    n = width * rows
    work = rng.normal(size=(3, n))
    fixed = rng.normal(size=(3, n))
    fixed *= 10.0 ** rng.integers(-16, 16, size=fixed.shape)
    for fraction in (0.0, 0.6, 1.0):
        mask = rng.random((rows, width)) < fraction
        expected = 0.0
        for i in range(rows):
            s = slice(i * width, (i + 1) * width)
            a, b, c = fixed[:, s]
            first, x, y = work[:, s]
            values = 2.0 * (first + a * x + b * y) + c
            expected += np.sum(values[mask[i]])
        result = _native.wstat_total(fixed, work, mask.view(np.uint8))
        if _native.short_stack_fp_supported():
            assert type(result) is float
            assert np.float64(result).tobytes() == expected.tobytes()
        else:
            assert result is None


def test_total_declines_invalid_groups_without_writes():
    work = np.ones((3, 16))
    fixed = work.copy()
    mask = np.ones((4, 4), dtype=np.uint8)
    for args in (
        (work, fixed, mask[:0]),
        (work, fixed, mask[:, ::-1]),
        (work, fixed, mask[:2]),
        (work[:, ::-1], fixed, mask),
        (work, fixed[::-1], mask),
        (work[:2], fixed, mask),
        (work, fixed[:2], mask),
        (work, fixed, mask * 2),
        (work, fixed * np.nan, mask),
        (work * np.inf, fixed, mask),
        (work, fixed, np.ones((1, 8193), dtype=np.uint8)),
        (work, fixed, np.ones((1025, 1), dtype=np.uint8)),
    ):
        before = [a.tobytes() for a in args]
        assert _native.wstat_total(*args) is None
        assert before == [a.tobytes() for a in args]
