"""Bitwise leave-one-out checks and public state transitions."""

import inspect
import itertools
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context

import astropy
import numpy as np
import pytest
from astropy import stats as stock
from astropy.stats.jackknife import jackknife_stats as original

import rastropy as rt
from rastropy import _native, stats
from rastropy.stats.jackknife import jackknife_stats

OP = "stats.jackknife_stats"
PINNED = (
    astropy.__version__ == "7.2.4"
    and np.__version__ == "2.5.5"
    and _native.short_stack_fp_supported()
)
native = pytest.mark.skipif(not PINNED, reason="pinned jackknife profile")
FUNCTIONS = [np.mean, np.average, np.sum, np.median, np.std, np.var]


def observe(x):
    if type(x) is tuple:
        return tuple(map(observe, x))
    v = np.asarray(x)
    return type(x), v.dtype.str, v.shape, v.strides, v.flags.num, v.tobytes()


def outcome(fn, *args, **kwargs):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            result = observe(fn(*args, **kwargs))
        except Exception as exc:
            result = type(exc), exc.args
    return result, [(w.category, str(w.message)) for w in caught]


@pytest.mark.parametrize("func", FUNCTIONS)
@pytest.mark.parametrize("dtype", ["<f4", ">f8", "<f8", ">i8", "u8", "i2", "u1"])
@pytest.mark.parametrize("layout", ["plain", "sliced", "reversed", "readonly", "broadcast"])
def test_public_results(func, dtype, layout):
    data = np.arange(91).astype(dtype)
    if data.dtype.kind == "f":
        data[:] = np.random.default_rng(91).normal(size=data.size)
        data[::7] = -0.0
    elif data.dtype.itemsize == 8:
        data[::4] = np.iinfo(dtype).max
    if layout == "sliced":
        data = data[1::2]
    elif layout == "reversed":
        data = data[::-1]
    elif layout == "readonly":
        data.flags.writeable = False
    elif layout == "broadcast":
        data = np.broadcast_to(data[:1], (38,))
    before = observe(data)
    level = np.float32(0.8) if layout == "plain" else 0.95
    expected = outcome(original, data, func, level)
    with rt.capture_dispatch() as calls:
        actual = outcome(stats.jackknife_stats, data, statistic=func, confidence_level=level)
    assert actual == expected and actual[0][0][0] is np.float64
    assert calls[(OP, "rust", func.__name__)] == int(PINNED)
    assert observe(data) == before


def test_deep_exports_scope_and_aliases():
    assert stats.jackknife_stats is jackknife_stats is stats.jackknife.jackknife_stats
    assert stats.jackknife_resampling is stock.jackknife_resampling
    assert inspect.signature(jackknife_stats) == inspect.signature(original)
    x = np.arange(68.0)
    expected = observe(original(x, np.mean))
    with rt.capture_dispatch() as events:
        with pytest.raises(ValueError, match="deliberate"), rt.accelerate_jackknife():
            with rt.accelerate_jackknife():
                from astropy.stats import jackknife_stats as active

                assert active is stock.jackknife.jackknife_stats
                assert inspect.signature(active) == inspect.signature(original)
                assert observe(active(x, np.mean)) == expected
                assert observe(original(x, np.mean)) == expected
                with ThreadPoolExecutor(1) as pool:
                    job = pool.submit(copy_context().run, active, x, np.mean)
                    assert observe(job.result()) == expected
            raise ValueError("deliberate")
        assert stock.jackknife_stats is stock.jackknife.jackknife_stats is original
        assert observe(active(x, np.mean)) == expected
    assert events[(OP, "rust", "mean")] == int(PINNED)


@native
def test_astroml_confidence_example_keeps_random_state():
    """Seed and estimator from astroML's chapter 4 confidence estimates."""
    x = np.random.RandomState(0).standard_normal(1000)
    before = observe(x)
    rng = np.random.get_state()
    expected = original(x, np.std)
    with rt.capture_dispatch() as calls, rt.accelerate_jackknife():
        result = stock.jackknife_stats(x, np.std)
    assert observe(result) == observe(expected)
    assert result[0] == np.float64(0.9877692831445253)
    assert calls[(OP, "rust", "std")] == 1
    assert observe(x) == before
    after = np.random.get_state()
    assert rng[0] == after[0] and rng[2:] == after[2:]
    assert np.array_equal(rng[1], after[1])


def test_foreign_patches_preserved(monkeypatch):
    def foreign(*args):
        return "patch"

    monkeypatch.setattr(stock, "jackknife_stats", original)
    with rt.accelerate_jackknife():
        stock.jackknife_stats = foreign
    with rt.accelerate_jackknife():
        assert stock.jackknife_stats is foreign
    assert stock.jackknife.jackknife_stats is original
    assert stock.jackknife_stats is foreign


@native
@pytest.mark.parametrize(
    "n",
    [2, 3, 7, 8, 9, 10, 16, 17, 127, 128, 129, 130, 257, 258, 259, 1001, 2049, 8193, 8194, 65538],
)
def test_every_small_row_and_sampled_large_rows(n):
    v = np.random.default_rng(n).normal(size=n)
    v[::11] = 1e57
    v[1::13] = -1e57
    v[2::17] = -0.0
    indices = range(n) if n <= 2049 else [0, 1, 7, 63, 128, n // 2 - 1, n // 2, n - 2, n - 1]
    for func in (np.sum, np.median, np.var) if n <= 8194 else (np.sum, np.median):
        rows = _native.jackknife_rows(v, func is np.median, func is np.var)
        expected = np.array([func(np.delete(v, i)) for i in indices])
        assert rows[list(indices)].tobytes() == expected.tobytes()
    if n <= 1001:
        for f in FUNCTIONS:
            assert observe(original(v, f)) == observe(jackknife_stats(v, f))


@native
def test_signed_zero_and_tiny_values():
    for n in (2, 3, 4, 5):
        for digits in itertools.product((-0.0, 0.0, -5e-324, 5e-324), repeat=n):
            a = np.array(digits)
            for func in (np.sum, np.median):
                expected = np.array([func(np.delete(a, i)) for i in range(n)])
                assert _native.jackknife_rows(a, func is np.median).tobytes() == expected.tobytes()


@pytest.mark.parametrize(
    "data,stat,level",
    [
        (np.array([]), np.mean, 0.95),
        (np.zeros(1), np.median, 0.95),
        (np.arange(3), np.mean, 0.0),
        (np.arange(4), np.sum, 1.0),
        (np.arange(5), np.sum, np.nan),
        (np.array([]), None, None),
        (np.eye(2), np.mean, 0.9),
        ([], np.mean, 0.9),
        (np.array(1), np.sum, 0.9),
        (np.array([1.0, np.nan, 4.0]), np.median, 0.95),
        (np.array([np.inf, -np.inf, 0.0]), np.mean, 0.95),
        (np.array([1e39, 1e38]).astype("f8") * 1e99, np.sum, 0.95),
        (np.full(6, 3e38, dtype="f4"), np.mean, 0.95),
        (np.ones(5, dtype=complex), np.sum, 0.95),
        (np.arange(6, dtype="f2"), np.mean, 0.95),
        (np.ma.array([3.0, 5.0, 8.0], mask=[True, False, False]), np.median, 0.95),
        (np.arange(10), np.ptp, 0.89),
        (np.arange(4), None, 0.95),
    ],
)
def test_reference_domains_and_failures(data, stat, level):
    expected = outcome(original, data, stat, level)
    with rt.capture_dispatch() as events, rt.accelerate_jackknife():
        assert outcome(stock.jackknife_stats, data, stat, level) == expected
    assert events[(OP, "astropy", "reference statistic")] == 1


def test_callback_observes_actual_matrix_and_original_sequence():
    def run(f):
        calls = []

        def statistic(v):
            calls.append(observe(v))
            if len(calls) == 4:
                raise RuntimeError("stop on third resample")
            return np.mean(v), np.var(v)

        return outcome(f, np.arange(7, dtype="i2"), statistic), calls

    expected = run(original)
    assert len(expected[1]) == 4
    assert run(jackknife_stats) == expected


@pytest.mark.parametrize("mode", ["disable", "backend", "errors", "kernel", "delete", "resample"])
def test_overrides(mode, monkeypatch):
    x = np.arange(8.0)

    def fail(*args, **kwargs):
        raise RuntimeError("caller")

    if mode == "disable":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
    if mode == "kernel":
        monkeypatch.setattr(_native, "jackknife_rows", None)
    if mode == "delete":
        monkeypatch.setattr(np, "delete", fail)
    if mode == "resample":
        monkeypatch.setattr(stock.jackknife, "jackknife_resampling", fail)
    with (
        rt.use_backend("astropy" if mode == "backend" else "auto"),
        np.errstate(over="raise" if mode == "errors" else "warn"),
        rt.capture_dispatch() as calls,
    ):
        assert outcome(jackknife_stats, x, np.mean) == outcome(original, x, np.mean)
    assert calls[(OP, "astropy", "reference statistic")] == 1


@native
def test_native_buffers():
    for a in (np.ones(1), np.arange(8.0)[::2]):
        with pytest.raises(ValueError, match="jackknife input"):
            _native.jackknife_rows(a, False)
    for v in (np.nan, np.inf, 1e101):
        assert _native.jackknife_rows(np.array([0.0, v]), False) is None
    buf = np.ndarray(7, "f8", buffer=bytearray(57), offset=1)
    buf[:] = np.arange(7.0)
    assert observe(original(buf, np.mean)) == observe(jackknife_stats(buf, np.mean))


@native
@pytest.mark.parametrize("size", [511, *range(512, 521), 1023, 1024, 1025, 1031, 1032])
def test_variance_at_packet_and_tree_boundaries(size):
    rng = np.random.default_rng(size)
    v = rng.normal(size=size)
    if size % 5 == 0:
        # Computing E[x**2] - E[x]**2 here would lose the whole signal.
        v = 1e12 + v / 256
    elif size % 5 == 1:
        v *= 1e-161
        v[::4] = -0.0
    elif size % 5 == 2:
        v[0::7], v[1::7] = 1e70, -1e70
    elif size % 5 == 3:
        v = np.full(size, -0.0)
    before = observe(v)
    rows = _native.jackknife_rows(v, False, True)
    expected = np.array([np.var(np.delete(v, i)) for i in range(size)])
    assert rows.tobytes() == expected.tobytes()
    assert observe(v) == before
    data = v if size % 5 != 4 else v.astype(">f4")[::-1]
    data.flags.writeable = False
    before = observe(data)
    for statistic in (np.var, np.std):
        stock_result = outcome(original, data, statistic)
        with rt.capture_dispatch() as calls, rt.accelerate_jackknife():
            actual = outcome(stock.jackknife_stats, data, statistic)
        assert actual == stock_result
        assert calls[(OP, "rust", statistic.__name__)] == 1
        assert observe(data) == before


@native
def test_variance_bound_and_largest_accepted_input():
    info = _native.build_info()
    assert info["jackknife_variance_lanes"] in (1, 4, 8)
    assert info["jackknife_variance_min_rows"] == 512
    x = np.random.default_rng(65536).normal(size=65536)
    before = observe(x)
    rows = _native.jackknife_rows(x, False, True)
    # The dense Astropy matrix would require almost 32 GiB. Use independent
    # NumPy rows on both sides of the split and both ends of the array.
    for i in (0, 1, 7, 8, 8191, 8192, 32759, 32760, 32767, 32768, 65528, 65534, 65535):
        assert rows[i].tobytes() == np.var(np.delete(x, i)).tobytes()
    assert observe(x) == before
    with pytest.raises(ValueError, match="jackknife input"):
        _native.jackknife_rows(np.empty(65537), False, True)
    for invalid in [np.nextafter(1e70, np.inf), -np.inf, np.nan]:
        y = x[:512].copy()
        y[-1] = invalid
        assert _native.jackknife_rows(y, False, True) is None
        with rt.capture_dispatch() as calls:
            assert outcome(stats.jackknife_stats, y, np.std) == outcome(original, y, np.std)
        assert calls[(OP, "astropy", "reference statistic")] == 1
