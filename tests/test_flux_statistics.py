"""Check the raw kernel independently of Gammapy and the fit admission gates."""

import numpy as np
import pytest
from scipy.interpolate import interp1d

from rastropy import _native

evaluate = _native.flux_statistics
pytestmark = pytest.mark.skipif(
    not _native.short_stack_fp_supported(), reason="requires the native binary64 profile"
)


@pytest.mark.parametrize("m", [3, 4, 5, 11, 21, 128, 1024])
def test_scipy_knot_neighborhoods_and_extrapolation(m):
    rng = np.random.default_rng(m)
    axis = np.geomspace(0.1, 10, m)
    for values in (np.zeros(m), np.arange(m), rng.normal(size=m)):
        f = interp1d(axis, values, kind="quadratic", bounds_error=False, fill_value="extrapolate")
        t, c, _ = f._spline.tck
        points = np.concatenate(
            [
                np.nextafter(t, -np.inf),
                t,
                np.nextafter(t, np.inf),
                rng.uniform(-20.0, 20.0, 137),
                [-0.0, 0.0, 1e-30, 1e29],
            ]
        )
        rows = np.tile(np.r_[t, c[:, 0]], (len(points), 1))
        rows.flags.writeable = points.flags.writeable = False
        got = evaluate(rows, points)
        assert got.shape == points.shape and got.dtype == points.dtype
        assert got.tobytes() == f(points).tobytes()


def test_signed_residuals_at_equal_neighbors_and_mixed_scales():
    rng = np.random.default_rng(20261218)
    a = rng.uniform(-1e15, 1e15, 4096)
    a[:5] = [0.0, -0.0, -1e-28, 1e-25, 1.0]
    scales = 10.0 ** rng.uniform(-80, 30, (2, len(a)))
    rows = np.column_stack((a, *scales))
    rows[0, 1] = np.nan  # unused positive-side trial at equality
    for x in (a.copy(), np.nextafter(a, np.inf), np.nextafter(a, -np.inf)):
        x[0] = 0.0
        before = rows.tobytes(), x.tobytes()
        expected = ((x - a) / np.where(x >= a, rows[:, 2], rows[:, 1])) ** 2
        result = evaluate(rows, x)
        assert result.tobytes() == expected.tobytes()
        assert before == (rows.tobytes(), x.tobytes())
        assert not np.shares_memory(rows, result) and not np.shares_memory(x, result)


@pytest.mark.parametrize("width", [0, 1, 2, 4, 5, 7, 8, 10, 2052, 2053])
def test_malformed_row_lengths(width):
    assert evaluate(np.ones((1, width)), np.ones(1)) is None


def test_limits_dtypes_strides_and_undefined_values():
    rows = np.ones((8, 3))
    x = np.ones(8)
    assert evaluate(rows[:0], x[:0]) is None
    assert evaluate(rows, x[:-1]) is None
    assert evaluate(rows[::-1], x) is None
    assert evaluate(rows, x[::-1]) is None
    for value in (np.inf, np.nan, -np.inf, 1.1e30):
        assert evaluate(rows, np.full(8, value)) is None
    for sigma in (np.inf, np.nan, -1.0, 0.0, 1e-81, 1e31):
        rows[-1, 2] = sigma
        assert evaluate(rows, x) is None
    for dtype in (np.float32, np.int64):
        with pytest.raises(TypeError):
            evaluate(rows, x.astype(dtype))
    assert evaluate(np.ones((8, 9)), x) is None
    knots = np.array([[0.0, 0.0, 0.0, 1.0, 1.0, 1.0, 0.0, 1.0, 2.0]])
    for col, value in ((1, np.nan), (3, 0.0), (4, -1.0), (6, np.inf), (8, 1e61)):
        bad = knots.copy()
        bad[0, col] = value
        assert evaluate(bad, x[:1]) is None
