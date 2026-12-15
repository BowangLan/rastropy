"""Independent symmetric-padding oracle and private binding failures."""

import numpy as np
import pytest
from scipy.ndimage import median_filter

from rastropy import _native


@pytest.mark.parametrize("side", [3, 5, 7, 9, 11, 13, 15])
@pytest.mark.parametrize(
    "shape", [(1, 1), (2, 5), (1, 259), (341, 1), (22, 22), (23, 27), (61, 88)]
)
def test_rank_and_storage(side, shape):
    rng = np.random.default_rng(267)
    values = rng.integers(-6, 6, shape).astype("f8")
    values[0, 0] = np.finfo(float).max
    values[-1, -1] = -np.finfo(float).max
    values.flags.writeable = False
    padded = np.pad(values, side // 2, mode="symmetric")
    windows = np.lib.stride_tricks.sliding_window_view(padded, (side, side))
    oracle = np.sort(windows.reshape(*shape, -1), axis=2)[:, :, side**2 // 2]
    a = _native.reflected_median(values, side)
    b = _native.reflected_median(values, side)
    assert type(a) is np.ndarray and a.flags.owndata and a.flags.writeable
    assert not np.shares_memory(a, values) and not np.shares_memory(a, b)
    assert a.shape == shape and a.dtype == np.float64
    assert a.tobytes() == b.tobytes() == oracle.tobytes() == median_filter(values, side).tobytes()


@pytest.mark.parametrize("side", [0, 1, 2, 4, 12, 17, 1000])
def test_invalid_size(side):
    with pytest.raises(ValueError, match="unsupported spatial"):
        _native.reflected_median(np.ones((16, 16)), side)


def test_invalid_layout():
    for a in (np.empty((4, 0)), np.ones((4, 7)).T, np.ones((8, 8))[:, ::2]):
        with pytest.raises(ValueError, match="unsupported spatial"):
            _native.reflected_median(a, 3)


@pytest.mark.parametrize("v", [-0.0, -np.inf, np.inf, np.nan, np.finfo(float).smallest_subnormal])
def test_nonnormal_pixel_declines(v):
    a = np.ones((32, 32))
    a[30, 23] = v
    assert _native.reflected_median(a, 11) is None
