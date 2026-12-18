"""Astropy's bootstrap consumes the process-wide legacy NumPy generator."""

import inspect
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context

import astropy
import numpy as np
import pytest
from astropy import stats as stock
from astropy.stats import bootstrap as original

import rastropy as rt
from rastropy import _native, stats
from rastropy.stats import _bootstrap

OP = "stats.bootstrap"
READY = (
    astropy.__version__ == "7.2.4"
    and np.__version__ == "2.5.5"
    and _native.short_stack_fp_supported()
)
FUNCTIONS = [None, np.median, np.sum, np.mean, np.var, np.std]


@pytest.fixture(autouse=True)
def restore_generator():
    state = np.random.get_state()
    try:
        yield
    finally:
        np.random.set_state(state)


def array(x):
    return type(x), x.dtype.str, x.shape, x.strides, x.flags.num, x.tobytes()


def observe(fn, *args, **kwargs):
    np.random.seed(65539)
    np.random.standard_normal()  # populate the Gaussian cache
    with warnings.catch_warnings(record=True) as messages:
        warnings.simplefilter("always")
        try:
            result = array(fn(*args, **kwargs))
        except Exception as exc:
            result = type(exc), exc.args
    key, state, i, has, cached = np.random.get_state()
    return (
        result,
        [(w.category, str(w.message)) for w in messages],
        (key, array(state), i, has, cached),
        np.random.bytes(256),
        np.random.standard_normal(),
    )


def compare(x, count=35, samples=None, func=None, eligible=True):
    before = array(x)
    options = dict(bootnum=count, samples=samples, bootfunc=func)
    expected = observe(original, x, **options)
    assert array(x) == before
    with rt.capture_dispatch() as calls:
        actual = observe(stats.bootstrap, x, **options)
    assert actual == expected
    assert array(x) == before
    if eligible and READY:
        assert actual[0][0] is np.ndarray
        assert calls == {(OP, "rust", "raw" if func is None else func.__name__): 1}
    else:
        assert calls == {(OP, "astropy", "reference bootstrap"): 1}


@pytest.mark.parametrize("func", FUNCTIONS)
@pytest.mark.parametrize(
    "n,width",
    [
        (1, 1),
        (2, 1),
        (3, 3),
        (5, 7),
        (8, 8),
        (9, 6),
        (15, 126),
        (16, 127),
        (16, 128),
        (17, 129),
        (64, None),
        (127, 63),
        (128, 64),
        (129, 17),
        (257, 513),
        (8192, 8192),
        (8193, 8193),
        (107, 16385),
        (19, 65536),
    ],
)
def test_stream_and_width_boundaries(func, n, width):
    x = np.random.default_rng(n).standard_normal(n)
    x[1::7] = -0.0
    x[::13] = 4.5
    compare(x, count=32 if width == 65536 else 35, samples=width, func=func)


@pytest.mark.parametrize("func", FUNCTIONS)
@pytest.mark.parametrize("dtype", ["<f8", ">f8", "<f4", ">i4", "i1", "u2", "<i8", ">u8"])
def test_reversed_and_readonly_dtype_policy(dtype, func):
    x = np.arange(96).astype(dtype)[::-2]
    if x.dtype.kind in "iu":
        x[::7] = np.iinfo(dtype).max
    x.flags.writeable = False
    ok = dtype.endswith("f8") or func is None or (x.dtype.kind in "iu" and x.itemsize <= 4)
    compare(x, samples=51, func=func, eligible=ok)


@pytest.mark.parametrize("func", FUNCTIONS[1:])
@pytest.mark.parametrize(
    "dtype,limit,accepted",
    [
        ("i8", -(2**31) - 1, False),
        (">i8", -(2**31), True),
        ("i8", 2**32 - 1, True),
        ("u8", 2**32 - 1, True),
        (">u8", 2**32, False),
    ],
)
def test_integral_exactness_limit(dtype, limit, accepted, func):
    data = np.arange(17).astype(dtype)
    data[::2] = limit
    compare(data, 32, 65536, func, eligible=accepted)


def test_documented_integer_mean_and_random_state():
    data = np.array([1, 2, 3, 4, 5, 6, 7, 8, 9, 0])
    compare(data, 10000, func=np.mean)


@pytest.mark.parametrize("func", FUNCTIONS)
def test_extremes_misaligned_and_broadcast(func):
    x = np.ndarray((12,), dtype=np.float64, buffer=bytearray(97), offset=1)
    tiny = np.finfo(np.float64).smallest_subnormal
    x[:] = [tiny, -tiny, -0.0, 0.0, -0.0, -tiny, 1e100, -1e100, 1e-180, -1.0, 1.0, -0.0]
    compare(x, func=func)
    compare(np.broadcast_to(x[2:3], (5,)), func=func)


@pytest.mark.parametrize("func", FUNCTIONS)
def test_many_uneven_batches(monkeypatch, func):
    monkeypatch.setattr(_bootstrap, "_MAX_BLOCK", 89)
    compare(np.arange(33.0), 103, 21, func)


@pytest.mark.parametrize(
    "x,count,width,func",
    [
        (np.arange(10.0), 31, None, np.mean),
        (np.arange(10.0), 32, 65537, np.sum),
        (np.arange(10.0), np.int64(33), None, np.mean),
        (np.arange(10.0), 35, np.int64(3), np.mean),
        (np.arange(10.0), 0, 2, None),
        (np.arange(10.0), 35, -1, np.median),
        (np.arange(10.0), 35, 0, None),
        (np.arange(10.0), 1.5, 2, None),
        (np.arange(0.0), 35, 2, None),
        (np.arange(0.0), 35, None, np.mean),
        (np.array(5.0), 35, None, np.std),
        (np.arange(10.0).reshape(5, 2), 35, None, None),
        (np.ma.array([1.0, 2.0], mask=[0, 1]), 35, None, np.mean),
        (np.array([np.nan, -np.inf]), 35, None, np.std),
        (np.array([1e310, -1e310]), 35, None, np.median),
        (np.array([1e308, -1e308]), 35, None, np.var),
        (np.arange(5.0), 35, None, lambda x: (x.min(), x.max())),
        (np.arange(5.0), 35, None, 42),
    ],
)
def test_reference_failures_and_warnings(x, count, width, func):
    compare(x, count, width, func, eligible=False)


def test_custom_probe_and_failure_consume_only_expected_draws():
    events = []

    def statistic(x):
        events.append(array(x))
        if len(events) == 5:
            raise LookupError("failed at draw four")
        return np.mean(x)

    x = np.arange(18.0)
    expected = observe(original, x, 100, bootfunc=statistic)
    reference = events.copy()
    events.clear()
    with rt.accelerate_bootstrap():
        assert observe(stock.bootstrap, x, 100, bootfunc=statistic) == expected
    assert len(events) == 5 and events == reference


def test_rng_override_disable_and_error_policy(monkeypatch):
    x = np.arange(15.0)
    with np.errstate(under="raise"):
        compare(x, func=np.var, eligible=False)
    with rt.use_backend("astropy"):
        compare(x, eligible=False)
    record = []
    draw = np.random.randint

    def watched(**options):
        record.append(options["size"])
        return draw(**options)

    monkeypatch.setattr(np.random, "randint", watched)
    compare(x, eligible=False)
    assert record == [15] * 70


def test_context_and_signature():
    assert stats.bootstrap is stats.funcs.bootstrap
    assert inspect.signature(stats.bootstrap) == inspect.signature(original)
    x = np.arange(11.0)
    reference = observe(original, x)
    with rt.capture_dispatch() as calls:
        with pytest.raises(ValueError, match="interruption"), rt.accelerate_bootstrap():
            with rt.accelerate_bootstrap():
                from astropy.stats import bootstrap as active

                assert active is stock.funcs.bootstrap
                assert inspect.signature(active) == inspect.signature(original)
                assert observe(active, x) == reference
                assert observe(original, x) == reference
                with ThreadPoolExecutor(1) as pool:
                    job = pool.submit(copy_context().run, observe, active, x)
                    assert job.result() == reference
            raise ValueError("interruption")
        assert stock.bootstrap is stock.funcs.bootstrap is original
        assert observe(active, x) == reference
    assert sum(calls.values()) == 1
    assert calls[(OP, "rust", "raw")] == int(READY)


def test_external_replacement_survives_cleanup(monkeypatch):
    monkeypatch.setattr(stock, "bootstrap", original)
    with rt.accelerate_bootstrap():
        saved = stock.funcs.bootstrap
        stock.bootstrap = None
        with rt.capture_dispatch() as log:
            assert observe(saved, np.arange(7.0)) == observe(original, np.arange(7.0))
        assert not log
    assert stock.bootstrap is None and stock.funcs.bootstrap is original


def test_private_binding_rejects_invalid_indices_and_shapes():
    for indices, width in (([-1], 1), ([3], 1), ([], 3), ([0, 2, 1], 2), ([0], 0)):
        with pytest.raises(ValueError):
            _native.bootstrap_rows(np.arange(3.0), np.array(indices, dtype="i8"), width, "median")


@pytest.mark.skipif(not READY, reason="pinned upstream tests")
def test_installed_astropy_bootstrap_examples():
    from astropy.stats.tests import test_funcs

    with rt.capture_dispatch() as calls, rt.accelerate_bootstrap():
        test_funcs.test_bootstrap()
        test_funcs.test_bootstrap_multiple_outputs()
    assert calls == {
        (OP, "rust", "mean"): 1,
        (OP, "astropy", "reference bootstrap"): 4,
    }


def test_replaced_legacy_bit_generator_delegates():
    saved = np.random.get_bit_generator()
    try:
        data = np.arange(16.0)
        np.random.set_bit_generator(np.random.PCG64(19))
        expected = original(data, bootfunc=np.mean)
        tail = np.random.bytes(80)
        np.random.set_bit_generator(np.random.PCG64(19))
        with rt.capture_dispatch() as calls:
            actual = stats.bootstrap(data, bootfunc=np.mean)
        assert array(actual) == array(expected)
        assert np.random.bytes(80) == tail
        assert calls == {(OP, "astropy", "reference bootstrap"): 1}
    finally:
        np.random.set_bit_generator(saved)


@pytest.mark.parametrize("seed", [0, 1, 42, 8192, 2**32 - 1])
def test_mixed_call_stream_with_rejections_and_cached_gaussian(seed):
    rng = np.random.default_rng(seed)
    population = []
    for n in (3, 5, 8, 15, 16, 17, 65, 129, 511):
        exponent = rng.integers(-1074, 331, size=n)
        x = np.ldexp(rng.uniform(-1.0, 1.0, size=n), exponent)
        population.append(x)

    def series(fn):
        np.random.seed(seed)
        start = np.random.standard_normal()
        results = []
        for x in population:
            for func in FUNCTIONS:
                results.append(array(fn(x, 32, bootfunc=func)))
        return results, start, np.random.standard_normal(), np.random.bytes(512)

    expected = series(original)
    with rt.capture_dispatch() as calls, rt.accelerate_bootstrap():
        assert series(stock.bootstrap) == expected
    assert sum(v for (_, path, _), v in calls.items() if path == "rust") == (
        len(population) * len(FUNCTIONS) if READY else 0
    )
