"""Exercise the two-level masked sum directly against NumPy."""

import numpy as np
import pytest

from rastropy import _native

pytestmark = pytest.mark.skipif(
    not _native.short_stack_fp_supported(),
    reason="Batched WStat requires the Linux x86-64 floating-point guard",
)


@pytest.mark.parametrize("width", [1, 7, 8, 9, 15, 16, 27, 127, 128, 129, 130, 257, 8191, 8192])
def test_masked_rows_match_numpy_bits(width):
    rng = np.random.default_rng(337 + width)
    rows = 7
    fixed, work = rng.normal(size=(2, 3, rows * width))
    work[0] *= np.exp2(rng.integers(-50, 51, size=rows * width))
    keep = rng.integers(0, 2, size=(rows, width), dtype=np.uint8)
    keep[0] = 0
    keep[1] = 1
    keep[2] = 1
    keep[2, 0] = 0
    keep[3] = 0
    keep[3, -1] = 1
    for x in fixed, work, keep:
        x.flags.writeable = False
    expected = 0.0
    for j, mask in enumerate(keep):
        row = slice(j * width, (j + 1) * width)
        first, source, background = work[:, row]
        on, off, gof = fixed[:, row]
        terms = first + on * source + off * background
        expected += np.sum((2 * terms + gof)[mask.astype(bool)])
    got = _native.wstat_total(fixed, work, keep)
    assert got is not None and np.float64(got).tobytes() == expected.tobytes()


@pytest.mark.parametrize(
    "rows,width,accepted",
    [
        (0, 1, False),
        (1, 0, False),
        (1024, 1, True),
        (1025, 1, False),
        (1, 8193, False),
        (128, 8192, True),
        (129, 8192, False),
    ],
)
def test_row_width_and_flattened_limits(rows, width, accepted):
    mask = np.ones((rows, width), dtype=np.uint8)
    fixed = np.zeros((3, mask.size))
    work = np.zeros_like(fixed)
    work[0] = 1.0
    assert _native.wstat_total(fixed, work, mask) == (2 * mask.size if accepted else None)


def test_invalid_planes_masks_and_nonfinite_sums():
    total = _native.wstat_total
    fixed = np.zeros((3, 6))
    work = np.zeros_like(fixed)
    mask = np.ones((2, 3), dtype=np.uint8)
    for args in (
        (fixed[:2], work, mask),
        (fixed, work[:2], mask),
        (fixed, work, mask[:, ::-1]),
        (fixed, work[:, ::-1], mask),
        (fixed, work, mask * 2),
    ):
        assert total(*args) is None
    work[0, 0] = np.nan
    assert total(fixed, work, mask) is None
    mask[0, 0] = 0
    assert total(fixed, work, mask) == 0.0
    work[0, 1] = work[0, 4] = np.finfo(float).max / 2
    assert total(fixed, work, mask) is None
