"""Complete-window comparisons through the same native path used by CCDProc."""

import numpy as np
import pytest
from scipy.ndimage import median_filter

from rastropy import _native

AVX2 = np._core._multiarray_umath.__cpu_features__.get("AVX2", False)


def check(a, side, *, palette=True):
    a.flags.writeable = False
    saved = a.tobytes()
    expected = median_filter(a, side, mode="reflect")
    out, resolved = _native.reflected_median_info(a, side)
    assert (resolved is not None) == (AVX2 and palette)
    assert out.tobytes() == expected.tobytes()
    assert a.tobytes() == saved and not a.flags.writeable
    assert out.dtype == a.dtype and out.shape == a.shape
    assert out.flags.c_contiguous and out.flags.writeable and out.flags.owndata
    assert not np.shares_memory(a, out)
    out.fill(np.nan)
    assert _native.reflected_median(a, side).tobytes() == expected.tobytes()
    return resolved


@pytest.mark.parametrize("side", range(3, 16, 2))
@pytest.mark.parametrize("kind", ["positive", "negative", "very_close"])
def test_odd_windows_across_partial_stripes(side, kind):
    rng = np.random.default_rng(287 + side)
    # The final stripe has one column. The first and last rows are reflected.
    raw = rng.integers(0, 213, size=(259, 513))
    values = (5000.0 + raw) * 1.1
    if kind == "negative":
        values *= -1
    if kind == "very_close":
        values = (np.float64(1).view("u8") + raw.astype("u8")).view("f8")
    assert check(values, side) in (0, None)


def test_collision_on_median_including_edges_and_extreme_tails():
    rng = np.random.default_rng(224)
    a = rng.integers(5000, 5200, size=(256, 512)).astype("f8")
    a[:14, :16] = 5050.0
    a[::2, :8] = np.nextafter(5050.0, np.inf)
    a[-16:, -13:] = np.finfo(float).max
    a[-15::2, -13:] = np.finfo(float).tiny
    a[-10:, -10:] = 5050.0
    a[-1, -1] = np.nextafter(5050.0, np.inf)
    a[74:94, 55:80] = -np.finfo(float).max
    resolved = check(a, 11)
    if AVX2:
        assert 0 < resolved < a.size


@pytest.mark.parametrize("delta", [-1, 0, 1])
def test_ambiguous_pixel_budget(delta):
    indices = np.arange(256 * 512).reshape(256, 512)
    data = 6000.0 + indices % 31
    count = data.size // 12 + delta
    # The 32-pixel sampling stride misses the adjacent float. The full
    # pass must count *both* representations in the ambiguous bucket.
    data.flat[:count] = 5000.0
    data.flat[1:count:2] = np.nextafter(5000.0, np.inf)
    resolved = check(data, 11, palette=delta <= 0)
    if AVX2 and delta <= 0:
        assert resolved == np.count_nonzero(median_filter(data, 11) < 6000.0)
        assert resolved > 0


def test_rare_levels_on_both_sides_of_common_pixels():
    indices = np.arange(256 * 512).reshape(256, 512)
    data = 6000.0 + indices % 31
    # Leave sampled values intact. The 3,000 singleton intensities exceed
    # the code budget. Each end must collapse separately around the middle.
    positions = np.flatnonzero(indices % 32)
    data.flat[positions[:1500]] = np.arange(4200, 5700)
    data.flat[positions[-1500:]] = np.arange(6100, 7600)
    resolved = check(data, 11)
    if AVX2:
        stock = median_filter(data, 11)
        low = np.count_nonzero(stock < 6000)
        high = np.count_nonzero(stock > 6030)
        assert low > 0 and high > 0
        assert resolved == low + high


@pytest.mark.parametrize(
    "shape,eligible",
    [
        ((256, 511), False),
        ((256, 512), True),
        ((256, 513), True),
        ((31, 4300), False),
        ((32, 4300), True),
        ((2800, 47), False),
        ((2800, 48), True),
    ],
)
def test_geometry_and_thresholds(shape, eligible):
    values = np.random.default_rng(391).integers(101, 108, size=shape).astype("f8")
    check(values, 5, palette=eligible)


def test_continuous_input_declines_and_nonfinite_pixel_never_reaches_palette():
    values = np.random.default_rng(87).normal(size=(256, 512))
    check(values, 7, palette=False)
    values.flags.writeable = True
    for value in (np.nan, -np.inf, -0.0, np.finfo("f8").smallest_subnormal):
        values[-1, -1] = value
        assert _native.reflected_median_info(values, 11) is None
