"""Compare Gaussian point measures with stock Astropy and the unscoped model."""

import inspect
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy import stats
from astropy.stats.bayesian_blocks import PointMeasures, bayesian_blocks

import rastropy as r
import rastropy.stats as fast
from rastropy import _native

ROUTE = ("stats.bayesian_blocks", "rust", "measures")


def snapshot(x):
    if type(x) is np.ndarray:
        return type(x), x.dtype.str, x.shape, x.strides, x.flags.num, x.base is None, x.tobytes()
    return x


def observe(fn, t, values, sigma, kwargs):
    # One caller-visible writable or read-only argument per comparison.
    x = values
    if isinstance(x, np.ndarray):
        x = values.copy()
        x.flags.writeable = values.flags.writeable
    with warnings.catch_warnings(record=True) as records:
        warnings.simplefilter("always")
        try:
            out = snapshot(fn(t, x, sigma, fitness="measures", **kwargs))
        except (ValueError, IndexError, TypeError, FloatingPointError) as exc:
            out = type(exc), str(exc)
    return out, [(w.category, str(w.message)) for w in records], snapshot(x)


def compare(t, x, sigma=None, **kwargs):
    before = snapshot(t), snapshot(x), snapshot(sigma)
    expected = observe(bayesian_blocks, t, x, sigma, kwargs)
    with r.capture_dispatch() as calls:
        assert observe(fast.bayesian_blocks, t, x, sigma, kwargs) == expected
        with r.accelerate_bayesian_blocks():
            assert observe(stats.bayesian_blocks, t, x, sigma, kwargs) == expected
    assert (snapshot(t), snapshot(x), snapshot(sigma)) == before
    return calls[ROUTE]


@pytest.mark.parametrize("seed", range(20))
@pytest.mark.parametrize("kind", ["steps", "cancellation", "constant", "all_breaks"])
def test_light_curves(seed, kind):
    rng = np.random.default_rng(seed)
    n = 32 + seed * 5
    order = rng.permutation(n)
    t = np.repeat(rng.exponential(size=n).cumsum()[order], 2).astype(">f8")[::2]
    t.flags.writeable = False
    x = rng.normal(size=n)
    if kind == "steps":
        x += np.cumsum(rng.normal(size=n) * 4)
    elif kind == "cancellation":
        x[::3], x[1::3] = 1e11, -1e11
    elif kind == "constant":
        x.fill(-0.0)
    else:
        x = np.arange(n) % 2 * 1e10
    sigma = [None, 0.25, np.array([2.0]), rng.uniform(0.01, 2, n).astype(">f4")][seed % 4]
    options = [{}, {"gamma": 1.0}, {"p0": 0.02}, {"ncp_prior": 0.05}][seed % 4]
    assert compare(t, x[order], sigma, **options) == 2


@pytest.mark.parametrize("n", [32, 63, 128])
def test_exact_tie_and_adjacent_priors(n):
    t = np.arange(n, dtype=float)
    x = np.zeros(n)
    x[n // 2 :] = 1.0
    pivot = (n - n // 2) * 0.5 - (n - n // 2) ** 2 / (2 * n)
    for p in [np.nextafter(pivot, 0), pivot, np.nextafter(pivot, np.inf)]:
        assert compare(t, x, ncp_prior=p) == 2


def test_reverse_sums_and_original_uncertainty_order():
    t = np.arange(72.0)[::-1]
    s = np.linspace(0.1, 2.4, len(t))
    x = np.sin(t)
    x[::15] = -0.0
    ref = x.copy()
    expected = PointMeasures().fit(t, ref, s)
    assert not np.array_equal(expected, PointMeasures().fit(t, x.copy(), s[::-1]))
    with r.accelerate_bayesian_blocks(), r.capture_dispatch() as calls:
        assert snapshot(PointMeasures().fit(t, x, s)) == snapshot(expected)
    assert calls[ROUTE] == 1
    assert x.tobytes() == ref.tobytes()
    assert not np.signbit(x[::15]).any()


def test_input_state_errors_and_fallback():
    t = np.arange(48.0)
    x = np.full(t.size, -0.0)
    assert compare(t[:1], x[:1]) == 0
    assert compare(t[:2], x[:2]) == 2
    assert compare(t[:31], x[:31]) == 2
    assert compare(t, None) == 0
    assert compare(t, x[:-1]) == 0
    assert compare(t, x, np.ones(18)) == 0
    assert compare(t, x, -1) == 0
    assert compare(t, x, 0) == 0
    assert compare(t, x, np.full(t.size, np.nan)) == 0
    assert compare(t, x, 1.0, gamma=-1) == 0
    assert compare(t, x, 1.0, ncp_prior=1001) == 0
    assert compare(t, x, 1.0, unknown=True) == 0
    assert compare(t, np.full(t.size, np.inf)) == 0
    assert compare(t, x, np.array(1.0, dtype=np.float16)) == 2
    assert compare(np.repeat(t[::2], 2), x) == 0
    x.flags.writeable = False
    assert compare(t, x) == 0
    with np.errstate(all="raise"):
        assert compare(t, t, sigma=0) == 0
        assert compare(t, t) == 0


def test_aliases_bound_methods_thread_and_scope_exit(monkeypatch):
    original = PointMeasures.fit
    model = PointMeasures(p0=0.012)
    t = np.arange(40.0)
    x = np.cos(t)
    expected = snapshot(model.fit(t, x))
    with pytest.raises(RuntimeError, match="unwind"), r.capture_dispatch() as calls:
        with r.accelerate_bayesian_blocks():
            assert stats.bayesian_blocks is bayesian_blocks
            assert inspect.signature(PointMeasures.fit) == inspect.signature(original)
            saved = model.fit
            ctx = copy_context()
            with r.accelerate_bayesian_blocks():
                assert snapshot(saved(t, x)) == expected
                assert snapshot(bayesian_blocks(t, x, fitness=model)) == expected
            assert snapshot(Context().run(saved, t, x)) == expected
            with ThreadPoolExecutor(1) as pool:
                assert snapshot(pool.submit(ctx.run, saved, t, x).result()) == expected
            with r.use_backend("astropy"):
                assert snapshot(saved(t, x)) == expected
            with monkeypatch.context() as change:
                change.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
                assert snapshot(saved(t, x)) == expected
            with monkeypatch.context() as change:
                change.setattr(_native, "bayesian_measures", None)
                assert snapshot(saved(t, x)) == expected
            raise RuntimeError("unwind")
    assert snapshot(ctx.run(saved, t, x)) == expected
    assert calls[ROUTE] == 2
    assert PointMeasures.fit is original and "fit" not in vars(PointMeasures)
    assert vars(model) == dict(p0=0.012, gamma=None, ncp_prior=None)


def test_subclass_and_foreign_patch():
    class Custom(PointMeasures):
        calls = 0

        def fitness(self, a_k, b_k):
            self.calls += 1
            return super().fitness(a_k, b_k)

    model = Custom()
    t = np.arange(40.0)
    try:
        with r.capture_dispatch() as calls, r.accelerate_bayesian_blocks():
            model.fit(t, t)
            PointMeasures.fit = marker = object()
        assert PointMeasures.fit is marker
        assert model.calls == len(t)
        assert calls[ROUTE] == 0
    finally:
        if "fit" in vars(PointMeasures):
            del PointMeasures.fit


def test_native_rejections():
    good = np.ones(33)
    for args in [
        (good, good[1:], 1.0),
        (good, good, np.inf),
        (good, good * np.nan, 1.0),
        (good * 0, good, 1.0),
        (good * -1, good, 1.0),
        (good, good, -1.0),
    ]:
        with pytest.raises(ValueError):
            _native.bayesian_measures(*args)
