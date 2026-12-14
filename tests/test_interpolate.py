"""Differential and state tests for interpolation from original neighbors."""

import inspect
import warnings
from importlib import import_module

import numpy as np
import pytest
from astropy import convolution as ref
from astropy import units as u
from hypothesis import given, settings
from hypothesis import strategies as st

from rastropy import _native, capture_dispatch, use_backend
from rastropy.convolution import interpolate_replace_nans as replace

stock = ref.interpolate_replace_nans


def state(a):
    return (
        type(a),
        a.shape,
        a.dtype.str,
        a.strides,
        a.flags.num,
        np.asarray(a).tobytes(),
        getattr(a, "unit", None),
        np.ma.getmaskarray(a).tobytes() if np.ma.isMaskedArray(a) else None,
    )


def compare(a, k, *, backend=None, callback=ref.convolve, **opts):
    watched = [a]
    if isinstance(k, ref.Kernel):
        watched.append(k.array)
    elif isinstance(k, np.ndarray):
        watched.append(k)
    if isinstance(opts.get("mask"), np.ndarray):
        watched.append(opts["mask"])
    snapshot = [state(x) for x in watched]

    def call(f):
        with warnings.catch_warnings(record=True) as seen:
            warnings.simplefilter("always")
            try:
                result = f(a, k, callback, **opts)
            except Exception as exc:
                result = None
                output = (type(exc), str(exc))
            else:
                assert type(result) is type(a)
                assert not any(np.shares_memory(x, result) for x in watched)
                output = state(result)
                if result.size and result.flags.writeable:
                    result.reshape(-1)[0:1] = result.reshape(-1)[-1:]
            assert snapshot == [state(x) for x in watched]
            return output, [(w.category, str(w.message)) for w in seen]

    expected = call(stock)
    with capture_dispatch() as hits:
        actual = call(replace)
    assert actual == expected
    if backend is not None:
        assert hits == {("interpolate_replace_nans", backend, ""): 1}
    if backend == "rust":
        assert actual[0][0] is np.ndarray
    return actual


@pytest.mark.parametrize("dtype", ["f4", "f8", ">f4", ">f8"])
@pytest.mark.parametrize("mode", ["fill", "wrap", "extend", None])
@pytest.mark.parametrize("layout", ["c", "f", "reverse", "step", "unaligned", "readonly"])
@pytest.mark.parametrize("shape", [(33,), (17, 19), (7, 9, 15)])
def test_exact_arrays(dtype, mode, layout, shape):
    rng = np.random.default_rng(123)
    a = rng.normal(size=shape).astype(dtype)
    a.flat[[0, 1, a.size // 2, a.size - 1]] = np.nan
    a.flat[7] = -0.0
    a.flat[8] = np.finfo(dtype).smallest_subnormal
    if layout == "f":
        a = np.asfortranarray(a)
    elif layout == "reverse":
        a = a[..., ::-1]
    elif layout == "step":
        a = a[..., ::2]
    elif layout == "unaligned":
        copy = np.ndarray(shape, dtype=dtype, buffer=bytearray(a.nbytes + 1), offset=1)
        copy[...] = a
        a = copy
    elif layout == "readonly":
        a.flags.writeable = False
    # Distinct axes and asymmetric weights catch accidental correlation.
    weights = rng.uniform(0.05, 4, size=(3, 5, 7)[-a.ndim :])
    compare(a, weights[..., ::-1], backend="rust", boundary=mode, fill_value=-7.75)


@pytest.mark.parametrize("dtype", ["f4", "f8"])
@pytest.mark.parametrize("shape", [(8,), (3, 8), (2, 3, 8)])
@pytest.mark.parametrize("width", [3, 5, 9, 17])
@pytest.mark.parametrize("mode", ["fill", "wrap", "extend"])
def test_oversized_kernels_and_thin_axes(dtype, shape, width, mode):
    a = np.arange(np.prod(shape), dtype=dtype).reshape(shape)
    a.flat[0] = a.flat[-1] = np.nan
    k = np.arange(1, width**a.ndim + 1, dtype="i4").reshape((width,) * a.ndim)
    compare(a, k, boundary=mode, fill_value=np.nan, backend="rust")


@pytest.mark.parametrize("dtype", ["f4", "f8", ">f4", ">f8"])
@pytest.mark.parametrize("mask_type", ["?", "i4", "u1"])
@pytest.mark.parametrize("mode", ["fill", "wrap", "extend", None])
def test_mask_affects_neighbors_only(dtype, mask_type, mode):
    a = np.arange(99, dtype=dtype).reshape(9, 11)
    mask = np.zeros(a.shape, dtype=mask_type)
    mask[4, 5:8] = 1
    a[4, 5] = np.nan
    a[4, 6] = 1e6
    k = ref.Gaussian2DKernel(1)
    compare(a, k, boundary=mode, mask=mask, backend="rust")
    assert replace(a, k, boundary=mode, mask=mask)[4, 6] == a[4, 6]


@settings(max_examples=200, deadline=None, derandomize=True)
@given(
    seed=st.integers(0, 2**32 - 1),
    dtype=st.sampled_from(("f4", "f8")),
    dim=st.integers(1, 3),
    mode=st.sampled_from(["fill", "wrap", "extend", None]),
    density=st.sampled_from([0.0, 0.005, 0.05, 0.5, 0.95, 1.0]),
    fill=st.sampled_from([np.nan, -10.25, 0.0]),
    masked=st.booleans(),
)
def test_generated(seed, dtype, dim, mode, density, fill, masked):
    rng = np.random.default_rng(seed)
    shape = tuple(rng.integers(1, 16, size=dim))
    width = tuple(rng.integers(0, 4, size=dim) * 2 + 1)
    a = rng.standard_normal(shape).astype(dtype)
    a[rng.random(shape) < density] = np.nan
    k = rng.random(width)
    k[k < 0.1] = 0
    mask = rng.random(shape) < 0.1 if masked else None
    compare(a, k, boundary=mode, fill_value=fill, mask=mask)


@pytest.mark.parametrize("dtype", ["f4", "f8"])
@pytest.mark.parametrize("sign", [1, -1])
@pytest.mark.parametrize("masked", [False, True])
@pytest.mark.parametrize("quiet", [False, True])
def test_nan_sign_payload_and_cast_warning(dtype, sign, masked, quiet):
    nbits = 32 if dtype == "f4" else 64
    bits = 0x7F800001 if nbits == 32 else 0x7FF0000000000001
    bits |= (int(sign < 0) << (nbits - 1)) | (int(quiet) << (22 if nbits == 32 else 51))
    a = np.arange(19, dtype=dtype)
    a.view("u" + dtype[1])[10] = bits
    mask = np.isnan(a) if masked else None
    compare(a, np.ones(3), mask=mask, backend="rust" if quiet else "astropy")


@pytest.mark.parametrize(
    "opts",
    [
        {"boundary": "valid"},
        {"boundary": 3},
        {"boundary": None},
        {"fill_value": "bad"},
        {"normalize_kernel": False},
        {"nan_treatment": "fill"},
        {"preserve_nan": True},
        {"mask": np.ones(2)},
        {"mask": np.zeros(3, dtype="f4")},
        {"normalization_zero_tol": 100},
        {"nonsense": 1},
    ],
)
@pytest.mark.parametrize("missing", [False, True])
def test_option_precedence(opts, missing):
    a = np.array([1.0, np.nan if missing else 0, 4])
    compare(a, np.ones(5), backend="astropy", **opts)


@pytest.mark.parametrize(
    "kernel",
    [
        np.ones(2),
        np.ones((3, 3)),
        np.zeros(3),
        np.ones(3) * 0.003,
        np.array([0, 1, 0]),
        np.array([-1.0, 3.0, -1.0]),
        np.array([np.nan, 1, 1]),
        np.array([1, 1, np.inf]),
        np.array([1e-110, 1, 1]),
        np.array([1e101, 1, 1]),
        np.ma.array([1, 2, 3], mask=[0, 1, 0]),
        np.array([1, 1, 1], dtype="complex128"),
        [1, 1, 1],
        object(),
    ],
)
def test_kernel_fallback(kernel):
    compare(np.array([1, np.nan, 2.0]), kernel, backend="astropy")


@pytest.mark.parametrize("shape", [(5,), (5, 7), (3, 5, 7)])
@pytest.mark.parametrize("mode", ["fill", "wrap", "extend", None])
def test_uncovered_holes_warn_or_raise_like_stock(shape, mode):
    a = np.full(shape, np.nan)
    k = np.ones((3,) * a.ndim)
    _, seen = compare(a, k, boundary=mode, backend="astropy")
    assert len(seen) == 1 and "post convolution" in seen[0][1]
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        for f in (stock, replace):
            with pytest.raises(seen[0][0], match="post convolution"):
                f(a, k, boundary=mode)


@pytest.mark.parametrize("dtype", ["i4", "u2", "f2", "c8", "c16"])
def test_other_dtypes(dtype):
    compare(np.arange(9).astype(dtype), np.ones(3), backend="astropy")


def test_callback_observes_original_arguments_and_mutations():
    k = np.array([1.0])
    for f in (stock, replace):
        a = np.array([1, np.nan, np.nan])
        calls = []

        def callback(x, weights, **kw):
            calls.append((x is a, weights is k, kw))
            x[1] = 3
            return np.full(3, 7)

        out = f(a, k, callback, boundary="wrap")
        assert np.array_equal(out, [1, np.nan, 7], equal_nan=True)
        assert np.array_equal(a, [1, 3, np.nan], equal_nan=True)
        assert calls == [
            (
                True,
                True,
                dict(
                    nan_treatment="interpolate",
                    normalize_kernel=True,
                    preserve_nan=False,
                    boundary="wrap",
                ),
            )
        ]


def test_signatures_defaults_identity_and_alias():
    deep = import_module("rastropy.convolution.convolve")
    assert deep.interpolate_replace_nans is replace
    assert inspect.signature(stock) == inspect.signature(replace)
    assert replace.__defaults__ == stock.__defaults__
    assert ref.interpolate_replace_nans is stock
    k = ref.Gaussian1DKernel(2)
    a = np.arange(100, dtype=float)
    a[10:20:3] = np.nan
    compare(a, k, backend="rust")
    compare(a, k, backend="astropy", callback=ref.convolve_fft)
    compare(a * u.Jy, k, backend="astropy")
    with use_backend("astropy"):
        compare(a, k, backend="astropy")
    with np.errstate(invalid="raise"):
        compare(a, k, backend="astropy")
    compare(a, k, backend="rust")


def test_original_neighbors_and_zero_weight_center():
    a = np.array([3.0, np.nan, np.nan, 11])
    k = np.array([1.0, 0, 20])
    compare(a, k, backend="rust")
    np.testing.assert_array_equal(replace(a, k), [3, 3, 11, 11])


@pytest.mark.parametrize("n", [1, 17, 31, 65, 127])
@pytest.mark.parametrize("dtype", ["f4", "f8"])
def test_no_missing_does_not_invoke_callback(n, dtype):
    def forbidden(*args, **kwargs):
        pytest.fail("callback ran on complete data")

    x = np.arange(n, dtype=dtype)
    assert state(replace(x, object(), forbidden, unexpected=True)) == state(x)
    compare(x, np.ones(3), backend="rust")


@pytest.mark.parametrize("dtype", ["f4", "f8"])
def test_private_buffer_bounds_and_late_decline(dtype):
    run = _native.interpolate_f32 if dtype == "f4" else _native.interpolate_f64
    x = np.arange(17, dtype=dtype)
    w = np.ones(3)
    x[0] = np.nan
    x[-2] = np.inf
    assert run(x, w, "wrap", 0) is None
    x[-2] = -1e31
    assert run(x, w, "wrap", 0) is None
    with pytest.raises(ValueError, match="C-contiguous"):
        run(x[::2], w, "wrap", 0)
    for k in [np.ones(4), np.empty(0), np.ones((3, 3)), np.ones(1048577)]:
        assert run(x, k, "fill", 0) is None
    x[-2] = np.nan
    assert run(x, w, "unknown", 0) is None
    assert run(x, w, "fill", np.inf) is None
    assert run(x, w, "valid", np.nan)[1][0] == 0
    assert run(x, np.ones(19), "valid", 0) is None
    assert run(np.ones((1,) * 4, dtype), np.ones((1,) * 4), "fill", 0) is None
    assert run(np.ones(1, dtype), np.ones(1), "fill", 0)[0].size == 0
