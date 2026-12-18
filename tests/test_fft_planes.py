"""Differential state and failure checks on Astropy's public FFT convolution."""

import importlib
import inspect
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy import convolution as original
from astropy import units as u
from astropy.nddata import NDData

import rastropy as rt
from rastropy import _native, convolution
from rastropy.convolution import _planes

STOCK = original.convolve_fft
RUST = ("convolution.convolve_fft", "rust", "reused spectrum and weights")
PREP = ("convolution.convolve_fft", "astropy", "prepare")
ACTIVE = _planes._ready()


def snapshot(x):
    if x is None:
        return None
    if isinstance(x, original.Kernel):
        x = x.array
    return (
        type(x),
        x.dtype.str,
        x.shape,
        x.flags.num,
        x.strides,
        np.asarray(x).tobytes(),
        getattr(x, "unit", None),
    )


def observed(fn, *args, **kwargs):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            result = fn(*args, **kwargs)
        except Exception as exc:
            data = type(exc), exc.args, str(exc), type(exc.__cause__)
        else:
            data = snapshot(result), snapshot(result.base)
    return data, [(w.category, str(w.message)) for w in caught]


def check(fn, *args, **kwargs):
    expected = observed(STOCK, *args, **kwargs)
    assert observed(fn, *args, **kwargs) == expected


@pytest.mark.parametrize("dtype", ["<f4", ">f4", "<f8", ">f8"])
@pytest.mark.parametrize("shape", [(1, 1), (2, 3), (5, 4), (14, 17), (65, 72), (150, 150)])
@pytest.mark.parametrize("kernel_shape", [(1, 1), (4, 2), (3, 5)])
def test_reuse_with_changing_pixels_and_output_views(dtype, shape, kernel_shape):
    rng = np.random.default_rng(72)
    k = rng.uniform(0.25, 2, kernel_shape).astype(dtype)
    mask = rng.random(shape) < 0.14
    mask.setflags(write=False)
    with rt.capture_dispatch() as calls, rt.reuse_fft_kernels() as fn:
        last = None
        for i in range(4):
            x = rng.normal(size=shape).astype(dtype)
            x.flat[::11] = [np.nan, np.inf, -np.inf, np.nan][i]
            if x.size > 1:
                x.flat[1] = -0.0
            x.setflags(write=False)
            before = snapshot(x), snapshot(k), snapshot(mask)
            kw = dict(mask=mask, crop=bool(i & 1), preserve_nan=bool(i & 2))
            ref, val = STOCK(x, k, **kw), fn(x, k, **kw)
            assert snapshot(ref) == snapshot(val)
            assert snapshot(ref.base) == snapshot(val.base)
            assert before == (snapshot(x), snapshot(k), snapshot(mask))
            assert not np.shares_memory(val, x)
            if last is not None:
                assert not np.shares_memory(val, last)
            last = val
            val.base.fill(123)
        assert calls[RUST] == 3 * ACTIVE and calls[PREP] == ACTIVE


def test_cached_masks_kernel_alias_and_changed_image():
    a = np.arange(88.0, dtype=float).reshape(8, 11)
    k = original.Gaussian2DKernel(1.2)
    mask = np.zeros(a.shape, bool)
    with rt.capture_dispatch() as calls, rt.reuse_fft_kernels() as fn:
        check(fn, a, k)
        a *= -1.5
        check(fn, a, k, mask=mask)
        mask[-1, -1] = True
        check(fn, a, k, mask=mask)
        a[-1, -1] = np.nan
        check(fn, a, k, preserve_nan=True)
        k.array.flat[-1] *= 2
        check(fn, a, k)
        check(fn, a, k.array.copy())
        check(fn, a.copy().astype(">f4"), k)
        check(fn, a.T.copy(), k)
        assert calls[RUST] == 4 * ACTIVE
        assert calls[PREP] == 4 * ACTIVE


@pytest.mark.parametrize(
    "option",
    [
        {"fft_pad": False},
        {"boundary": "wrap"},
        {"boundary": None},
        {"boundary": "extend"},
        {"psf_pad": False},
        {"fill_value": np.nan},
        {"min_wt": 0.1},
        {"nan_treatment": "fill"},
        {"normalize_kernel": False},
        {"return_fft": True},
        {"dealias": True},
        {"complex_dtype": np.complex64},
        {"bad_argument": True},
        {"mask": np.zeros((7, 8), bool)},
        {"mask": np.ones((8, 8), int)},
        {"nan_treatment": "bad"},
        {"fftn": None},
    ],
)
def test_unsupported_options_preserve_failures_and_warnings(option):
    a = np.arange(64.0).reshape(8, 8)
    k = np.ones((3, 3))
    with rt.capture_dispatch() as calls, rt.reuse_fft_kernels() as fn:
        check(fn, a, k)
        check(fn, a, k, **option)
        assert not calls[RUST]
        check(fn, a, k)
        assert calls[RUST] == ACTIVE


def test_unsupported_types_and_custom_transform():
    a = np.arange(64.0).reshape(8, 8)
    k = np.ones((3, 3))
    events = []

    def fft(x):
        events.append(x.shape)
        return np.fft.fftn(x)

    with rt.capture_dispatch() as calls, rt.reuse_fft_kernels() as fn:
        check(fn, a, k)
        for x in (a.tolist(), a.astype(int), a[:, ::-1], np.ma.array(a, mask=a < 4), a * u.Jy):
            check(fn, x, k)
        check(fn, a, k, fftn=fft)
        assert len(events) == 6
        check(fn, NDData(a), k)
        check(fn, a, np.ones(3))
        check(fn, a, kernel=np.zeros_like(k))
        check(fn, a)
        check(fn, kernel=k)
        check(fn, a, k, array=a)
        with np.errstate(divide="raise"):
            check(fn, a, k)
        assert not calls[RUST]


def test_bindings_and_retained_callback():
    deep = importlib.import_module("rastropy.convolution.convolve")
    a = np.ones((4, 7))
    k = np.ones((2, 2))
    assert convolution.convolve_fft is STOCK
    with pytest.raises(LookupError), rt.capture_dispatch() as calls:
        with rt.reuse_fft_kernels() as fn:
            assert inspect.signature(fn) == inspect.signature(STOCK)
            assert convolution.convolve_fft is deep.convolve_fft is fn
            assert original.convolve_fft is STOCK
            copied = copy_context()
            check(fn, a, k)
            with rt.reuse_fft_kernels() as inner:
                check(inner, a, k)
            with rt.use_backend("astropy"):
                check(fn, a, k)
            Context().run(check, fn, a, k)
            with ThreadPoolExecutor(1) as pool:
                pool.submit(check, fn, a, k).result()
            assert calls[RUST] == ACTIVE
            raise LookupError
    assert convolution.convolve_fft is deep.convolve_fft is STOCK
    with rt.capture_dispatch() as calls:
        check(fn, a, k)
        assert not calls

    def retained():
        with rt.capture_dispatch() as counts:
            check(fn, a, k)
            check(fn, a, k)
            assert not counts

    copied.run(retained)


def test_fp_changes_and_late_invalid_values(monkeypatch):
    a = np.linspace(-1, 1, 64).reshape(8, 8)
    k = np.ones((3, 3))
    with rt.capture_dispatch() as calls, rt.reuse_fft_kernels() as fn:
        check(fn, a, k)
        with monkeypatch.context() as m:
            m.setattr(_native, "short_stack_fp_supported", lambda: False)
            check(fn, a, k)
            check(fn, a, k.copy() * 2)
        check(fn, a, k)
        assert calls[PREP] == calls[RUST] == ACTIVE
        a[-1, -1] = 2.0**128
        check(fn, a, k)
        assert calls[RUST] == ACTIVE


@pytest.mark.parametrize("dtype,raw", [(">f4", 0x7F800001), ("<f8", 0x7FF0000000000001)])
def test_signaling_nan_is_delegated(dtype, raw):
    a = np.ones((7, 4), dtype=dtype)
    k = np.ones((2, 3))
    with rt.capture_dispatch() as calls, rt.reuse_fft_kernels() as fn:
        a[-1, -1] = np.nan
        check(fn, a, k)
        a.view(dtype.replace("f", "u"))[-1, -1] = raw
        check(fn, a, k)
        assert not calls[RUST]


def test_invalid_buffer_dimensions():
    a = np.arange(12.0, dtype=">f8").reshape(3, 4)
    raw = a.view("u1")
    for h, w in ((3, 3), (2, 4), (1, 1), (0, 4), (3, 0), (3, 2**40)):
        assert _native.fft_plane(raw, (3, 4), (h, w), True, bytes(12)) is None
    assert _native.fft_plane(raw, (3, 4), (5, 6), True, bytes(11)) is None
    assert _native.fft_plane(raw, (3, 4), (5, 6), True, bytes(12), np.zeros((6, 2), "u1")) is None
    assert _native.fft_plane(raw[:, ::-1], (3, 4), (5, 6), True, bytes(12)) is None
    assert _native.fft_plane(raw[:, :12].copy(), (3, 4), (5, 6), True, bytes(12)) is None
    with pytest.raises(TypeError):
        _native.fft_plane(a, (3, 4), (5, 6), True, bytes(12))


@pytest.mark.parametrize("dtype", ["<f4", ">f4", "<f8", ">f8"])
@pytest.mark.parametrize("shape", [(1, 1), (17, 1), (1, 20), (14, 17), (65, 72), (150, 150)])
def test_clear_plane_scan_checks_every_lane(dtype, shape):
    data = bytearray(1 + int(np.prod(shape)) * np.dtype(dtype).itemsize)
    a = np.ndarray(shape, dtype=dtype, buffer=data, offset=1)
    rng = np.random.default_rng(97)
    k = rng.random((4, 7))
    with rt.capture_dispatch() as calls, rt.reuse_fft_kernels() as fn:
        check(fn, a, k)
        for i in (0, a.size // 2, a.size - 1):
            a[:] = rng.normal(size=shape)
            a.flat[i] = -0.0
            check(fn, a, k)
            a.flat[i] = np.finfo(dtype).smallest_subnormal
            check(fn, a, k, crop=False)
        a.flat[-1] = np.inf
        check(fn, a, k)
        check(fn, a, k, preserve_nan=True)
        assert calls[RUST] == 7 * ACTIVE
        assert calls[PREP] == 2 * ACTIVE
