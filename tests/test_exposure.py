"""Compare original Astropy reducers, summaries and their storage and state."""

import pickle
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context

import numpy as np
import pytest
from astropy.stats import SigmaClippedStats, sigma_clipped_stats

import rastropy as r
from rastropy import _native, stats


def same(actual, expected):
    assert type(actual) is type(expected)
    assert actual.dtype == expected.dtype and actual.shape == expected.shape
    assert actual.strides == expected.strides and actual.flags.num == expected.flags.num
    assert actual.tobytes() == expected.tobytes()
    assert type(actual.base) is type(expected.base)
    if actual.base is not None:
        assert actual.base.shape == expected.base.shape
        assert actual.base.flags.num == expected.base.flags.num
        assert actual.base.strides == expected.base.strides
        assert actual.base.tobytes() == expected.base.tobytes()
    assert pickle.dumps(actual, protocol=5) == pickle.dumps(expected, protocol=5)


def invoke(fn, promote=False):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("error" if promote else "always")
        try:
            result = fn()
        except Exception as exc:
            return None, (type(exc), str(exc))
        return result, [(w.category, str(w.message)) for w in seen]


def compare(a, b):
    assert a[1] == b[1]
    if b[0] is None:
        assert a[0] is None
    elif type(b[0]) is tuple:
        for actual, expected in zip(a[0], b[0], strict=True):
            same(actual, expected)
    else:
        same(a[0], b[0])


def cube(shape):
    x = np.random.default_rng(243).normal(120, 6, shape)
    x[0].flat[::13] += 100
    x[:, ...].reshape(len(x), -1)[:, :6] = np.array([-0.0, 0.0, 1.0, 1e-95, -1e95, 1e95])
    return x


@pytest.mark.parametrize(
    "shape", [(2, 2048), (3, 49, 29), (6, 1, 1025), (11, 33, 33), (64, 3, 4, 86)]
)
@pytest.mark.parametrize("center", ["mean", "median"])
@pytest.mark.parametrize("ddof", [0, 1])
@pytest.mark.parametrize("negative", [False, True])
def test_local_and_original(shape, center, ddof, negative):
    x = cube(shape)
    x.flags.writeable = False
    before = x.tobytes()
    kwargs = dict(axis=-x.ndim if negative else 0, cenfunc=center, std_ddof=ddof, sigma=2.5)
    ref = invoke(lambda: sigma_clipped_stats(x, **kwargs))
    assert ref[0] is not None
    with r.capture_dispatch() as calls:
        local = invoke(lambda: stats.sigma_clipped_stats(x, **kwargs))
    compare(local, ref)
    assert calls == {("stats.sigma_clipped_stats", "rust", "stack summary"): 1}
    with r.accelerate_sigma_clip() as scope:
        scoped = invoke(lambda: sigma_clipped_stats(x, **kwargs))
    compare(scoped, ref)
    assert scope.reductions == 3
    assert scope.stacks == int(center == "mean")
    assert x.tobytes() == before
    for out in [*local[0], *scoped[0]]:
        assert not np.shares_memory(out, x)


@pytest.mark.parametrize("n", [2, 3, 4, 5, 6, 7, 8, 15, 16, 17, 31, 32, 33, 63, 64])
@pytest.mark.parametrize("name", ["mean", "median", "sum", "var", "std"])
def test_mutable_summary(n, name):
    rng = np.random.default_rng(n)
    x = cube((n, 2063))
    obj = SigmaClippedStats(x, axis=0)
    # The public data can be changed between method calls.
    values = rng.choice(
        [-1e75, 1e75, -0.0, 0.0, 1.0, -1.0, np.nextafter(1.0, 2.0), np.nan], size=x.shape
    )
    values[0] = x[0]
    obj.data[:] = values
    obj.data[1:, 2] = np.nan
    obj.data[:, 3] = -0.0
    fn = getattr(obj, name)
    ref = fn()
    with r.accelerate_sigma_clip() as handle:
        actual = getattr(obj, name)()
        same(actual, ref)
        assert not np.shares_memory(obj.data, actual)
        actual.flat[0] = -129.0
        obj.data[0, 0] = 7.0
        again = getattr(obj, name)()
        same(again, fn())
        assert not np.shares_memory(actual, again)
        assert handle.reductions == 2


@pytest.mark.parametrize(
    "case",
    [
        "ddof",
        "empty",
        "inf",
        "invalid",
        "axis",
        "layout",
        "float32",
        "huge",
        "tiny",
        "too_short",
        "disabled",
        "callback",
        "mask",
        "readonly",
        "swapped",
    ],
)
@pytest.mark.parametrize("promote", [False, True])
def test_fallbacks(case, promote, monkeypatch):
    x = cube((6, 32, 43))
    kw = dict(cenfunc="median", axis=0)
    if case == "ddof":
        kw["std_ddof"] = 10
    if case == "empty":
        x[:, 0, 0] = np.nan
    if case == "inf":
        x[0, 0, 0] = np.inf
    if case == "invalid":
        kw["axis"] = 17
    if case == "axis":
        kw["axis"] = 2
    if case == "layout":
        x = x[:, :, ::-1]
    if case == "float32":
        x = np.arange(x.size, dtype="f4").reshape(x.shape)
    if case == "huge":
        x[0, 0, 0] = 1e300
    if case == "tiny":
        x[:, 0, 0] = 1e-300
    if case == "too_short":
        x = x[:1]
    if case == "disabled":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
    if case == "callback":
        kw["stdfunc"] = np.nanstd
    if case == "mask":
        kw["mask"] = np.zeros(x.shape, dtype=bool)
    if case == "readonly":
        x.flags.writeable = False
    if case == "swapped":
        x = x.astype(">f8")
    before = x.tobytes()
    ref = invoke(lambda: sigma_clipped_stats(x, **kw), promote)
    with r.capture_dispatch() as calls:
        local = invoke(lambda: stats.sigma_clipped_stats(x, **kw), promote)
    compare(local, ref)
    if case not in {"inf", "readonly", "huge"}:
        assert all(k[1] != "rust" for k in calls)
    with r.accelerate_sigma_clip():
        compare(invoke(lambda: sigma_clipped_stats(x, **kw), promote), ref)
    assert x.tobytes() == before


@pytest.mark.parametrize("name", ["var", "std"])
def test_ddof_and_failure_signatures(name):
    obj = SigmaClippedStats(cube((9, 1025)), axis=0)
    stock = getattr(obj, name)
    with r.accelerate_sigma_clip() as handle:
        fn = getattr(obj, name)
        for a, k in [
            ((1,), {}),
            ((), {"ddof": 2}),
            ((5,), {"ddof": 1}),
            ((1, 2), {}),
            ((), {"bad": 33}),
            ((20,), {}),
            ((None,), {}),
        ]:
            compare(invoke(lambda: fn(*a, **k)), invoke(lambda: stock(*a, **k)))
        assert handle.reductions == 2


def test_thread_and_restore():
    obj = SigmaClippedStats(cube((5, 1025)), axis=0)
    expected = obj.mean()
    original = SigmaClippedStats.mean
    with r.accelerate_sigma_clip() as scope:
        captured = obj.mean
        with ThreadPoolExecutor(1) as pool:
            same(pool.submit(captured).result(), expected)
        with r.use_backend("astropy"):
            same(obj.mean(), expected)
        same(Context().run(obj.mean), expected)
        assert scope.reductions == 0
        same(obj.mean(), expected)
        assert scope.reductions == 1
    same(captured(), expected)
    assert scope.reductions == 1 and scope.restored
    assert SigmaClippedStats.mean is original
    with pytest.raises(RuntimeError, match="replacement"):
        with r.accelerate_sigma_clip():
            SigmaClippedStats.mean = original
    assert SigmaClippedStats.mean is original


def test_native_validation_and_flags():
    x = cube((4, 1024))
    mask = np.zeros(x.shape, "u1")
    mask[1, 1] = 255
    expected = x.copy()
    expected[1, 1] = np.nan
    out = _native.exposure_reduce(x, "stats", 0, mask)
    for a, b in zip(
        out,
        [np.nanmean(expected, 0), np.nanmedian(expected, 0), np.nanstd(expected, 0)],
        strict=True,
    ):
        assert a.tobytes() == b.tobytes()
    for bad in [mask[:2], mask[:, ::-1]]:
        with pytest.raises(ValueError, match="mask"):
            _native.exposure_reduce(x, "stats", 0, bad)
    with pytest.raises(ValueError, match="unknown"):
        _native.exposure_reduce(x, "else", 0)
    assert _native.exposure_reduce(x, "var", len(x)) is None
    assert _native.exposure_reduce(x[:3], "mean", 0) is None
    for v in [np.inf, -np.inf, 1e-150, 1e150, np.array(0x7FF0000000000001, dtype="u8").view("f8")]:
        x[0, 0] = v
        assert _native.exposure_reduce(x, "stats", 0) is None
