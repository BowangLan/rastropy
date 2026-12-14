"""Cross-check the fused leading-axis kernel and every nested buffer boundary."""

import sys
import warnings

import numpy as np
import pytest
from astropy import stats as ref

from rastropy import _native, stats


def check(actual, expected, frames):
    for a, b in zip(actual, expected, strict=True):
        assert type(a) is type(b) is np.ndarray
        assert (a.shape, a.strides, a.dtype, a.flags.num) == (
            b.shape,
            b.strides,
            b.dtype,
            b.flags.num,
        )
        assert a.tobytes() == b.tobytes()
        assert type(a.base) is type(b.base)
        assert not np.shares_memory(a, frames)


@pytest.mark.parametrize("n", [2, 3, 4, 5, 6, 7, 8, 9, 15, 16, 17, 31, 32, 33, 63, 64])
@pytest.mark.parametrize("scale", ["std", "mad_std"])
@pytest.mark.parametrize("center", ["mean", "median"])
@pytest.mark.parametrize("passes", [1, 3, None])
def test_named(n, scale, center, passes, monkeypatch):
    rng = np.random.default_rng(244 + n)
    x = rng.standard_normal((n, 41, 51))
    x[:, 0, 0] = -0.0
    x[:, 1, 0] = np.arange(n)
    x[0, 2:, -1] = 300.0
    x[:, 3:, 8] = 3.0
    if center == "mean" and scale == "mad_std":
        # Guarantee a live sample even when MAD collapses to zero.
        x[:] = rng.integers(-30, 31, size=x.shape)
        x[n // 2 : 2 * (n // 2)] = -x[: n // 2]
        if n % 2:
            x[-1] = 0.0
        x[:, 0, 0] = -0.0
    x.flags.writeable = False
    before = x.tobytes()
    options = dict(
        axis=-3,
        maxiters=passes,
        cenfunc=center,
        stdfunc=scale,
        sigma_lower=2.25,
        sigma_upper=2.25 if center == "mean" and scale == "mad_std" else 3.25,
        std_ddof=0,
    )
    expected = ref.sigma_clipped_stats(x, **options)
    # Fail if either the previous two-stage route or the full reference handles it.
    from rastropy import _sigma_axis

    def missed(*args, **kwargs):
        pytest.fail("fused route declined an eligible stack")

    monkeypatch.setattr(_sigma_axis, "direct_stack", missed)
    monkeypatch.setattr(ref, "sigma_clipped_stats", missed)
    check(stats.sigma_clipped_stats(x, **options), expected, x)
    assert x.tobytes() == before


@pytest.mark.parametrize("center", ["mean", "median"])
@pytest.mark.parametrize("scale", ["std", "mad_std"])
@pytest.mark.parametrize("n", [4, 5, 6, 8, 12, 19, 64])
def test_cutoffs_and_partition_cancellation(center, scale, n):
    rng = np.random.default_rng(n)
    a = np.nextafter(1.0, 2.0)
    x = rng.choice([-1e80, 1e80, -1.0, 1.0, -a, a, 1e-80, -0.0, 0.0, 0.0, 2.0, 4.0], (n, 2049))
    # Exact ties, signed zeros and cutoffs one binary64 step either side.
    x[:, :5] = np.array([0.0, -0.0, a, 1.0, -1.0])
    x[:, 5] = np.arange(n) % 2
    for sigma in [1.0, a, np.nextafter(1.0, 0.0), 2.0, 2.95]:
        kw = dict(
            cenfunc=center,
            stdfunc=scale,
            axis=0,
            sigma=sigma,
            maxiters=1 if scale == "mad_std" and center == "mean" else 4,
        )
        with warnings.catch_warnings(record=True) as records:
            warnings.simplefilter("always")
            expected = ref.sigma_clipped_stats(x, **kw)
            observed = [(w.category, str(w.message)) for w in records]
            records.clear()
            answer = stats.sigma_clipped_stats(x, **kw)
            assert observed == [(w.category, str(w.message)) for w in records]
        check(answer, expected, x)


@pytest.mark.parametrize("dtype", ["f4", "f8", "u2", "i2", "u4", "i4"])
@pytest.mark.parametrize("index", range(4))
def test_nested_array_validation(dtype, index):
    good = np.ones((32, 32), dtype=dtype)
    good.flags.writeable = False
    frames = [good] * 4
    masks = [None] * 4
    f = _native.fused_exposures
    unaligned = np.ndarray(good.shape, dtype=dtype, buffer=bytearray(good.nbytes + 1), offset=1)
    for bad in (unaligned, good.T, good.ravel(), good.astype(good.dtype.newbyteorder("S"))):
        frames[index] = bad
        try:
            result = f(frames, masks, "stats", 0)
        except (ValueError, TypeError):
            continue
        assert result is None
    frames[index] = good
    for bad in (np.zeros(1024, "u1"), np.zeros(good.shape, "u1").T):
        masks[index] = bad
        with pytest.raises(ValueError):
            f(frames, masks, "stats", 0)
    masks[index] = np.full_like(good, 255, "u1")
    masks[index].flags.writeable = False
    refs = sys.getrefcount(good)
    for _ in range(5):
        result = f(frames, masks, "stats", 0)
        assert all(p.flags.owndata for p in result)
        assert (result[0] == 1).all() and (result[2] == 0).all()
    assert refs == sys.getrefcount(good)
    assert not good.flags.writeable and (good == 1).all()
    assert not masks[index].flags.writeable and (masks[index] == 255).all()


def test_last_bad_sample_declines_transaction():
    x = np.ones((4, 1025))
    f = _native.fused_exposures
    for bad in [np.nan, np.inf, -np.inf, 1e-101, 1e101]:
        x[-1, -1] = bad
        assert f(list(x), [], "average_ccd", 0) is None
    x.fill(1.0)
    masks = np.zeros_like(x, dtype="u1")
    masks[:, -1] = 255
    assert f(list(x), list(masks), "stats", 0) is None
    with pytest.raises(ValueError):
        f(list(x), [None], "stats", 0)
    for opts in [
        ("mean", "std", 3, 3, 0),
        ("median", "mad", 3, 3, 3),
        ("mean", "std", np.nan, 2, 3),
    ]:
        assert f(list(x), [], "stats", 0, opts) is None
