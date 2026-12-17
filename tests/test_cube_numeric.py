"""The three integration algorithms have different association and masking rules."""

import numpy as np
import pytest

from rastropy import _native

pytestmark = pytest.mark.skipif(
    not _native.short_stack_fp_supported() or np.__version__ != "2.5.5",
    reason="checked NumPy reduction tree and FP environment required",
)


def raw_args(a, z, step, order, method):
    return [
        a.view(np.uint8).reshape(len(z), -1),
        z,
        step,
        order,
        method,
        ["<f4", ">f4", "<f8", ">f8"].index(a.dtype.str),
    ]


def numpy_model(a, z, step, order, method):
    a = a.astype(a.dtype.newbyteorder("="))
    z = z[:, None, None]
    good = np.isfinite(a)
    a[~good] = 0
    w = a * step
    if method == 2:
        out = np.full(a.shape[1:], np.nan)
        for i, j in np.ndindex(out.shape):
            ok = good[:, i, j]
            if not np.any(ok):
                continue
            f = w[:, i, j][ok]
            x = z[:, 0, 0][ok]
            total = f.sum()
            if order == 0:
                out[i, j] = total
            else:
                mean = (f * x).sum() / total
                out[i, j] = mean if order == 1 else (f * (x - mean) ** 2).sum() / total
        return out
    total = w.sum(axis=0)
    if order == 0:
        total[~good.any(axis=0)] = np.nan
        return total
    mean = ((a * z * step) if method == 1 else (w * z)).sum(axis=0) / total
    if order == 1:
        return mean
    delta = (z - mean) ** 2
    return ((a * delta * step) if method == 1 else (w * delta)).sum(axis=0) / total


@pytest.mark.parametrize("n", [2, 7, 8, 9, 15, 16, 17, 127, 128, 129, 136, 257, 450, 1024, 4096])
@pytest.mark.parametrize("dtype", ["<f4", ">f4", "<f8", ">f8"])
def test_channel_order_and_compacted_rays(n, dtype):
    rng = np.random.default_rng(301000 + n)
    a = rng.normal(size=(n, 3, 11)).astype(dtype)
    a[1::3, 1, 3] = np.nan
    a[1:, 2, 0] = np.inf
    a[0, 2, 1] = -np.inf
    a[-1, 0, 0] = -0.0
    a.flags.writeable = False
    z = 1.03 * np.arange(n, dtype=np.float64)
    z.flags.writeable = False
    original = (a.tobytes(), z.tobytes())
    for method in range(3):
        for order in range(3):
            args = raw_args(a, z, np.float64(2.6708990359840707), order, method)
            actual = _native.cube_moment(*args)
            expected = numpy_model(a, z, *args[2:5])
            assert actual is not None and actual.dtype == np.float64
            assert actual.tobytes() == expected.tobytes(), (order, method)
    assert (a.tobytes(), z.tobytes()) == original


@pytest.mark.parametrize("method", range(3))
def test_missing_values_and_zero_weight(method):
    a = np.full((8, 2, 9), 1.0, dtype=">f4")
    a[:, 0, 0] = np.nan
    args = raw_args(a, np.arange(8.0), 1.0, 0, method)
    assert np.isnan(_native.cube_moment(*args)[0])
    args[3] = 1
    result = _native.cube_moment(*args)
    if method == 2:
        assert np.isnan(result[0])
    else:
        assert result is None
    a[4:, 1, 0] = -1
    assert _native.cube_moment(*args) is None
    args[3] = 0
    assert _native.cube_moment(*args)[9].tobytes() == np.float64(0).tobytes()


def test_byte_views_and_precision_guards():
    a = np.ones((8, 2, 9), dtype=">f4")
    args = raw_args(a, np.arange(8.0), 1.0, 1, 0)
    assert _native.cube_moment(*args) is not None
    for index, arg in [
        (0, args[0][:, ::-1]),
        (0, args[0][:-1].copy()),
        (0, np.zeros((8, 23), "u1")),
        (1, np.arange(16.0)[::2]),
        (1, np.arange(7.0)),
        (1, np.full(8, np.nan)),
        (1, np.full(8, 2.0**46)),
        (1, np.full(8, 2.0**-33)),
        (2, 0.0),
        (2, 2.0**-33),
        (2, np.inf),
        (2, 2.0**33),
        (3, 3),
        (4, 3),
        (5, 4),
    ]:
        invalid = args.copy()
        invalid[index] = arg
        assert _native.cube_moment(*invalid) is None
    a.view(">u4")[3, 1, 1] = 0x7F800001
    assert _native.cube_moment(*args) is None
    for value in [2.0**121, 2.0**-121]:
        b = np.full(a.shape, value)
        assert _native.cube_moment(*raw_args(b, np.arange(8.0), 1.0, 1, 1)) is None
    for n in (1, 4097):
        assert (
            _native.cube_moment(*raw_args(np.ones((n, 2, 3)), np.arange(float(n)), 1.0, 1, 0))
            is None
        )


@pytest.mark.parametrize("dtype", ["<f4", ">f4", "<f8", ">f8"])
def test_all_five_channel_signed_mask_patterns(dtype):
    # Every sequence over a five-symbol alphabet, including both signs
    # of zero. Separate zero denominators so fallback cannot hide an error
    # on a different sightline. A common positive width makes the exact
    # denominator classification independent of reference reduction order.
    from itertools import product

    values = [-1.0, -0.0, 0.0, 1.0, np.nan]
    all_rays = np.array(list(product(values, repeat=5)), dtype=dtype)
    assert len(all_rays) == 3125
    z = np.array([0.0, -1.75, -3.25, -5.0, -7.0])
    step = np.float64(1.75)
    valid = np.isfinite(all_rays).any(axis=1)
    nonzero = np.count_nonzero(all_rays == 1, axis=1) != np.count_nonzero(all_rays == -1, axis=1)
    for method in range(3):
        for order in range(3):
            accepted = nonzero | (~valid if method == 2 else False) | (order == 0)
            # Reverse neighboring spectra in the second row while leaving
            # the spectral direction unchanged.
            rows = all_rays[accepted].T
            data = np.empty((5, 2, rows.shape[1]), dtype=dtype)
            data[:, 0] = rows
            data[:, 1] = rows[:, ::-1]
            got = _native.cube_moment(*raw_args(data, z, step, order, method))
            expected = numpy_model(data, z, step, order, method)
            assert got is not None and got.tobytes() == expected.tobytes()

            # An early return on one bad ray cannot stand in for the rest.
            small = np.ones((5, 2, 2), dtype=dtype)
            args = raw_args(small, z, step, order, method)
            for ray in all_rays[~accepted]:
                small[:, 1, 1] = ray
                assert _native.cube_moment(*args) is None


@pytest.mark.parametrize("dtype", ["<f4", ">f4", "<f8", ">f8"])
def test_closed_intensity_offset_and_width_limits(dtype):
    # Use one intensity per sightline so no dim signal is lost to a
    # brighter channel. The centroid remains inside the order-2 domain.
    if dtype.endswith("4"):
        low, high = np.finfo(np.float32).smallest_subnormal, np.finfo(np.float32).max
    else:
        low, high = 2.0**-120, 2.0**120
    data = np.empty((2, 2, 2), dtype=dtype)
    data[:] = [[low, high], [-low, -high]]
    z = np.array([2.0**-32, 2.0**45])
    for step in [np.float64(2.0**-32), np.float64(2.0**32)]:
        for method in range(3):
            for order in range(3):
                got = _native.cube_moment(*raw_args(data, z, step, order, method))
                expected = numpy_model(data, z, step, order, method)
                assert got is not None and got.tobytes() == expected.tobytes()
    for limit in [np.nextafter(2.0**-32, 0), np.nextafter(2.0**32, np.inf)]:
        assert _native.cube_moment(*raw_args(data, z, limit, 0, 0)) is None
    for limit in [np.nextafter(2.0**-32, 0), np.nextafter(2.0**45, np.inf)]:
        outside = np.array([0.0, limit])
        assert _native.cube_moment(*raw_args(data, outside, 1.0, 1, 0)) is None


@pytest.mark.parametrize("method", range(3))
def test_centroid_limits_only_guard_the_second_moment(method):
    # With two channels at zero and one, the centroid is x1 / (x0 + x1).
    # These binary64 values give the indicated rounded mean exactly.
    z = np.array([0.0, 1.0])
    step = np.float64(1.0)
    for x0, x1, mean, safe in [
        (1.0, 2.0**-101, 2.0**-101, False),
        (1.0, 2.0**-100, 2.0**-100, True),
        (1.0, 0.0, 0.0, True),
        (2.0**-50 - 1, 1.0, 2.0**50, True),
        (2.0**-51 - 1, 1.0, 2.0**51, False),
    ]:
        data = np.ones((2, 2, 2))
        data[0] = x0
        data[1] = x1
        first = _native.cube_moment(*raw_args(data, z, step, 1, method))
        assert first is not None and np.all(first == mean)
        second = _native.cube_moment(*raw_args(data, z, step, 2, method))
        if safe:
            assert second is not None
            assert second.tobytes() == numpy_model(data, z, step, 2, method).tobytes()
        else:
            assert second is None
