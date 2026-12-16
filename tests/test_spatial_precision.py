"""Force collisions in approximate tile keys and compare the full result bits."""

import numpy as np
import pytest
from scipy.ndimage import median_filter

from rastropy import _native


@pytest.mark.parametrize("size", range(3, 16, 2))
@pytest.mark.parametrize("shape", [(1, 71), (83, 1), (2, 3), (64, 65), (81, 42)])
@pytest.mark.parametrize("kind", ["positive", "negative", "mixed", "extreme"])
def test_close_ranks_and_repeated_reflections(size, shape, kind):
    rng = np.random.default_rng(84071)
    bits = rng.integers(0, 1024, size=shape, dtype=np.uint64)
    a = (bits + np.float64(1).view(np.uint64)).view(np.float64)
    if kind == "negative":
        a *= -1
    if kind == "mixed":
        a[::2] *= -1
        a[::3, ::5] = 0
    if kind == "extreme":
        f = np.finfo("f8")
        a.flat[::3] = f.tiny
        a.flat[1::3] = -f.max
        a.flat[2::5] = f.max
    a.flags.writeable = False
    before = a.tobytes()
    expected = median_filter(a, size=size, mode="reflect")
    got = _native.reflected_median(a, size)
    assert got.dtype == expected.dtype and got.shape == expected.shape
    assert got.tobytes() == expected.tobytes()
    assert got.flags.owndata and got.flags.writeable
    assert not np.shares_memory(a, got)
    assert a.tobytes() == before and not a.flags.writeable
