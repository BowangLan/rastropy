"""Differential checks for leading-axis clipping, including mutable Astropy objects."""

import pickle
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context
from itertools import product

import numpy as np
import pytest
from astropy.stats import SigmaClip, sigma_clip
from astropy.utils.exceptions import AstropyUserWarning

import rastropy as r
from rastropy import _native, stats

PAIRS = [("mean", "std"), (np.mean, np.std), (np.ma.mean, np.ma.std), (np.nanmean, np.nanstd)]
HOOKS = ("_sigmaclip_noaxis", "_sigmaclip_fast", "_sigmaclip_withaxis")


def stack(shape=(6, 37, 43), dtype="f8"):
    rng = np.random.default_rng(242)
    x = rng.normal(1340.0, 10.0, shape).astype(dtype)
    x[0, ...] += 8
    x[-1].flat[::5] += 8000
    x[:, ..., 0] = 1.0
    x[:, ..., 1] = 0.0
    x[0, ..., 1] = -0.0
    return x


def snapshot(v):
    if not isinstance(v, np.ndarray):
        return type(v), repr(v)
    chain = []
    base = v
    while base is not None:
        chain.append((type(base), base.shape, base.dtype.str, base.strides, base.flags.num))
        base = base.base
    attrs = ()
    if type(v) is np.ma.MaskedArray:
        attrs = (v._sharedmask, v._hardmask, v._baseclass, repr(v._fill_value), snapshot(v._mask))
    return chain, attrs, np.asarray(v).tobytes()


def observe(clip, x, opts, error=False):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("error" if error else "always")
        try:
            out = clip(x, **opts)
        except Exception as e:
            status = (type(e), str(e))
        else:
            out = out if isinstance(out, tuple) else (out,)
            y = out[0]
            status = (
                tuple(map(snapshot, out)),
                np.shares_memory(y, x),
                y is x,
                tuple(v is clip._min_value for v in out),
                tuple(v is clip._max_value for v in out),
                pickle.dumps(out, protocol=5),
            )
            if y.flags.writeable and y.size:
                y.flat[0] = 19
            if len(out) > 1 and isinstance(out[1], np.ndarray) and out[1].size:
                out[1].flat[0] = -423
            if type(y) is np.ma.MaskedArray and type(y._mask) is np.ndarray:
                y._mask.flat[0] = True
        return (
            status,
            [(w.category, str(w.message)) for w in seen],
            snapshot(x),
            snapshot(clip._min_value),
            snapshot(clip._max_value),
            clip._niterations,
            repr(clip),
        )


@pytest.mark.parametrize("center,scale", PAIRS)
@pytest.mark.parametrize(
    "masked,copy,bounds,axis", list(product([True, False], [True, False], [True, False], [0, -3]))
)
def test_object_and_direct_function(center, scale, masked, copy, bounds, axis):
    options = dict(masked=masked, copy=copy, return_bounds=bounds, axis=axis)
    args = dict(sigma_lower=1.8, sigma_upper=1.6, cenfunc=center, stdfunc=scale, maxiters=1)
    ref = SigmaClip(**args)
    expected = observe(ref, stack(), options)
    with r.capture_dispatch() as calls, r.accelerate_sigma_clip() as scope:
        clip = SigmaClip(**args)
        actual = observe(clip, stack(), options)
    assert scope.stacks == 1 and scope.restored and sum(calls.values()) == 1
    assert actual == expected
    a, b = stack(), stack()
    old = sigma_clip(a, **args, **options)
    with r.capture_dispatch() as calls:
        new = stats.sigma_clip(b, **args, **options)
    assert calls["stats.sigma_clip", "rust", "stack"] == 1
    assert pickle.dumps(old, protocol=5) == pickle.dumps(new, protocol=5)
    assert snapshot(a) == snapshot(b)


@pytest.mark.parametrize("dtype", ["f4", "f8"])
@pytest.mark.parametrize("frames", [2, 3, 6, 8, 17, 64])
@pytest.mark.parametrize("limit", [1, 2, 5, None])
def test_numeric_limits(dtype, frames, limit):
    x = stack((frames, 2051), dtype)
    f = np.finfo(dtype)
    ceiling = 1e100 if dtype == "f8" else f.max
    floor = 1e-100 if dtype == "f8" else f.tiny
    x[:, 2] = ceiling
    x[::2, 2] = -ceiling
    x[:, 3] = floor
    x[::2, 3] = -floor
    x[:, 4] = np.nextafter(x[:, 4], 0)
    x.flags.writeable = False

    def make():
        return SigmaClip(
            cenfunc="mean", stdfunc="std", maxiters=limit, sigma_lower=1.25, sigma_upper=1.75
        )

    opts = dict(axis=0, copy=False, masked=True, return_bounds=True)
    expected = observe(make(), x, opts)
    with r.accelerate_sigma_clip() as scope:
        actual = observe(make(), x, opts)
    assert actual == expected
    assert scope.stacks == 1


@pytest.mark.parametrize("dtype", ["f4", "f8"])
@pytest.mark.parametrize("edge", [1.0, np.nextafter(1.0, 0.0), np.nextafter(1.0, 2.0)])
def test_exact_threshold(dtype, edge):
    x = np.empty((2, 2048), dtype=dtype)
    x[0, :] = -1.0
    x[1, :] = 1.0
    with r.accelerate_sigma_clip() as scope:
        y = sigma_clip(x, sigma=edge, cenfunc="mean", axis=0, maxiters=1)
    assert scope.stacks == 1
    assert np.all(y.mask == (edge < 1))


@pytest.mark.parametrize("center,scale", PAIRS[1:])
@pytest.mark.parametrize("shape", [(4, 1024), (6, 1, 1377), (8, 16, 8, 9), (64, 1025)])
def test_cancellation_multiple_shapes_and_reuse(center, scale, shape):
    values = np.array([1e100, -1e100, 0.0, -0.0, 1e-100, -1e-100, 1.0, np.nextafter(1.0, 2.0)])
    data = np.random.default_rng(344).choice(values, shape)

    def run():
        f = SigmaClip(sigma=3.0, maxiters=1, cenfunc=center, stdfunc=scale)
        return [
            observe(f, a, dict(axis=0, return_bounds=True))
            for a in (data.copy(), np.zeros_like(data), np.zeros((0, 2)))
        ]

    expected = run()
    with r.accelerate_sigma_clip() as s:
        answer = run()
    assert answer == expected
    assert s.stacks == 2


@pytest.mark.parametrize(
    "case",
    [
        "int",
        "metadata",
        "nan",
        "inf",
        "tiny",
        "huge",
        "strides",
        "fortran",
        "mask",
        "endian",
        "few",
        "small",
        "many",
        "fewpixels",
        "alias",
        "grow",
        "kwargs",
        "axis",
        "tuple",
        "bad",
        "mean32",
        "iterate",
        "custom",
        "readonly",
        "thread_limit",
        "disabled",
        "changed",
        "object",
    ],
)
def test_declines_and_failures(case):
    class Clip(SigmaClip):
        pass

    def run():
        a = stack()
        f = SigmaClip(cenfunc="mean", maxiters=1)
        kw = dict(axis=0, return_bounds=True, copy=False)
        if case == "int":
            a = a.astype(int)
        elif case == "metadata":
            a = a.view(np.dtype(float, metadata={"a": 1}))
        elif case in ("nan", "inf", "tiny", "huge"):
            a[-1, -1, -1] = {"nan": np.nan, "inf": np.inf, "tiny": 1e-105, "huge": 1e104}[case]
        elif case == "strides":
            a = a[:, ::-1]
        elif case == "fortran":
            a = np.asfortranarray(a)
        elif case == "mask":
            a = np.ma.array(a, mask=a > 1340)
        elif case == "endian":
            a = a.astype(">f8")
        elif case == "few":
            a = a[:1]
        elif case == "small":
            a = a[:2]
        elif case == "many":
            a = stack((65, 1024))
        elif case == "fewpixels":
            a = stack((6, 1023))
        elif case == "alias":
            kw["axis"] = np.int64(0)
        elif case == "grow":
            f = SigmaClip(cenfunc="mean", maxiters=1, grow=1.0)
        elif case == "kwargs":
            kw["masked"] = np.bool_(False)
        elif case == "axis":
            kw["axis"] = 1
        elif case == "tuple":
            kw["axis"] = (0,)
        elif case == "bad":
            kw["axis"] = 7
        elif case == "mean32":
            f = SigmaClip(cenfunc=np.mean, stdfunc=np.std, maxiters=1)
            a = a.astype("f4")
        elif case == "iterate":
            f = SigmaClip(cenfunc=np.ma.mean, stdfunc=np.ma.std, maxiters=2)
        elif case == "custom":
            f = SigmaClip(cenfunc=np.median, stdfunc=np.std, maxiters=1)
        elif case == "readonly":
            a.flags.writeable = False
            kw["masked"] = False
        elif case == "thread_limit":
            f = SigmaClip(cenfunc="mean", maxiters=1001)
        elif case == "changed":
            f.unexpected = 1
        elif case == "object":
            f = Clip(cenfunc="mean")
        return observe(f, a, kw, error=case == "nan")

    expected = run()
    with r.use_backend("astropy" if case == "disabled" else "auto"), r.accelerate_sigma_clip() as s:
        actual = run()
    assert actual == expected
    assert s.stacks == 0
    if case == "nan":
        assert expected[0][0] is AstropyUserWarning
    if case == "readonly":
        assert expected[0][0] is ValueError


def bindings():
    return tuple(vars(SigmaClip)[k] for k in HOOKS)


def test_scoped_bindings_and_isolation():
    old = bindings()
    f = SigmaClip(cenfunc="mean")
    data = stack()
    with r.accelerate_sigma_clip() as s:
        assert all(a is not b for a, b in zip(old, bindings(), strict=True))
        saved = f._sigmaclip_fast
        Context().run(f, data, axis=0)
        with ThreadPoolExecutor(1) as pool:
            pool.submit(f, data, axis=0).result()
        assert s.stacks == 0
        f(data, axis=0)
        assert s.stacks == 1
    saved(data, axis=0, masked=True, return_bounds=False, copy=False)
    assert s.stacks == 1 and bindings() == old


@pytest.mark.parametrize("name", HOOKS)
def test_replacement_cleanup(name):
    old = bindings()

    def foreign(*args):
        raise AssertionError

    try:
        with pytest.raises(RuntimeError, match="refusing"):
            with r.accelerate_sigma_clip():
                setattr(SigmaClip, name, foreign)
        assert getattr(SigmaClip, name) is foreign
        assert all(k == name or getattr(SigmaClip, k) is v for k, v in zip(HOOKS, old, strict=True))
    finally:
        setattr(SigmaClip, name, old[HOOKS.index(name)])


def test_native_boundary():
    fn = _native.sigma_clip_stack
    x = stack()
    assert fn(x, 0.0, 1.0, 1) is None and fn(x, 1.0, np.nan, 1) is None
    assert fn(x, 1.0, 1.0, 1001) is None and fn(x, 1.0, 1.0, 0) is None
    assert fn(x[:1], 1.0, 1.0, 1) is None
    assert fn(x.reshape(-1), 1.0, 1.0, 1) is None
    with pytest.raises(ValueError):
        fn(x[:, :, ::2], 1.0, 1.0, 1)
    with pytest.raises(TypeError):
        fn(x.astype(int), 1.0, 1.0, 1)
    y = np.empty((2, 2048))
    y[0] = -1.0
    y[1] = 1.0
    assert fn(y, 0.5, 0.5, 2) is None
    y[0, 0] = np.nan
    assert fn(y, 1.0, 1.0, 1) is None
