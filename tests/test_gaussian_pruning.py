"""Observable behavior of long Gaussian fits across changes of pruning strategy."""

import warnings

import numpy as np
import pytest
from astropy.stats import bayesian_blocks as stock
from astropy.stats.bayesian_blocks import PointMeasures

import rastropy as rt
from rastropy import _native
from rastropy.stats import bayesian_blocks as accelerated

ROUTE = ("stats.bayesian_blocks", "rust", "measures")


def snapshot(a):
    if type(a) is not np.ndarray:
        return (type(a), a)
    return (type(a), a.dtype.str, a.shape, a.strides, a.flags.num, type(a.base), a.tobytes())


def observe(fn, t, values, errors, *, view=False, writable=True, **options):
    if view:
        buffer = np.full(2 * values.size, 42.0, dtype=values.dtype)
        x = buffer[::-2]
        x[:] = values
    else:
        buffer = x = values.copy()
    x.flags.writeable = writable
    before = snapshot(t), snapshot(errors)
    with warnings.catch_warnings(record=True) as messages:
        warnings.simplefilter("always")
        try:
            output = fn(t, x, errors, fitness="measures", **options)
        except (ValueError, TypeError, IndexError, FloatingPointError) as e:
            result = (type(e), e.args)
        else:
            result = snapshot(output)
            assert not any(
                np.shares_memory(output, a) for a in (t, x, errors) if isinstance(a, np.ndarray)
            )
    assert (snapshot(t), snapshot(errors)) == before
    return result, snapshot(x), snapshot(buffer), [(w.category, str(w.message)) for w in messages]


def compare(t, x, s, *, route=True, **options):
    binding = PointMeasures.fit
    expected = observe(stock, t, x, s, **options)
    with rt.capture_dispatch() as calls:
        assert observe(accelerated, t, x, s, **options) == expected
        with rt.accelerate_bayesian_blocks():
            assert observe(stock, t, x, s, **options) == expected
    assert PointMeasures.fit is binding
    assert calls[ROUTE] == (2 if route else 0)
    return expected[0]


@pytest.mark.parametrize("n", [383, 384, 385, 1023, 1024, 1025, 4096])
@pytest.mark.parametrize("mode", ["quiet", "dip", "frequent"])
def test_strategy_thresholds(n, mode):
    rng = np.random.default_rng(n)
    t = np.cumsum(rng.uniform(0.1, 3, n))
    s = rng.uniform(0.65, 1.55, n)
    x = rng.normal(size=n) * s
    if mode == "dip":
        x[n // 2 : n // 2 + 32] -= 3.5
    if mode == "frequent":
        x += 8.0 * (np.arange(n) // 32 % 2)
    x[::91] = -0.0
    compare(t, x, s, p0=0.05, view=mode == "dip")


@pytest.mark.parametrize("prior", [np.nextafter(128.0, 0.0), 128.0, np.nextafter(128.0, np.inf)])
def test_ambiguous_final_step_and_original_tie_order(prior):
    t = np.arange(1024, dtype=np.float64)
    x = np.repeat([0.0, 1.0], 512)
    # One block and the two half-blocks differ in unpenalized score by 128.
    result = compare(t, x, 1.0, ncp_prior=prior)
    if prior == 128.0:
        assert result[-1] == np.asarray([0.0, 1023.0]).tobytes()


@pytest.mark.parametrize("kind", ["mixed", "cancellation", "constant", "dormant", "buffer"])
def test_weight_and_energy_limits(kind):
    n = 1536
    t = np.arange(n, dtype=float)
    s = np.ones_like(t)
    x = np.ones_like(t)
    if kind == "mixed":
        s = np.geomspace(1e-12, 1e12, n)
        x = np.random.default_rng(39).normal(size=n)
    elif kind == "cancellation":
        x[1::2] = -1
        x *= np.nextafter(1e12, 0)
    elif kind == "constant":
        x[::12] = np.nextafter(1.0, 0)
    elif kind == "dormant":
        x[:] = np.nextafter(0.0, 1)
    else:
        x[1::2] = 0
    result = compare(t, x, s, ncp_prior=1 / 64 if kind == "buffer" else 7.0)
    if kind == "buffer":
        # Astropy's finite output buffer loses the first internal boundary.
        assert result[-1] == np.r_[0.0, t[1:-1] + 0.5, t[-1]].tobytes()


@pytest.mark.parametrize("sigma", [None, 1.0, np.array([1.0]), np.array(1.0)])
def test_unsorted_prebound_method_and_sigma(sigma):
    n = 1088
    rng = np.random.default_rng(93)
    order = rng.permutation(n)
    t = np.arange(n, dtype=np.int64)[order]
    x = rng.normal(size=n)
    x[::16] = -0.0
    compare(t, x, sigma, view=True, gamma=0.002)
    ref = PointMeasures(gamma=0.002)
    fast = PointMeasures(gamma=0.002)
    bound = fast.fit
    a, b = x.copy(), x.copy()
    expected = ref.fit(t, a, sigma)
    with rt.accelerate_bayesian_blocks(), rt.capture_dispatch() as calls:
        # A bound method still points to the original descriptor.
        assert snapshot(bound(t, b, sigma)) == snapshot(expected)
        assert not calls
        assert snapshot(fast.fit(t, b, sigma)) == snapshot(expected)
        assert calls == {ROUTE: 1}
    assert vars(fast) == vars(ref) and snapshot(a) == snapshot(b)


def test_failure_order_state_and_forced_fallback():
    n = 1089
    t = np.arange(n, dtype=float)
    x = np.full(n, -0.0)
    s = np.ones_like(t)
    repeated = t.copy()
    repeated[-1] = repeated[-2]
    assert compare(repeated, x, s, route=False)[0] is ValueError
    compare(t, x, s, route=False, writable=False)
    compare(t, x, s[:-1], route=False)
    with rt.use_backend("astropy"):
        compare(t, x, s, route=False)


@pytest.mark.parametrize("n", [1024, 1025, 2048])
def test_independent_numpy_prefix_recurrence(n):
    rng = np.random.default_rng(7 + n)
    w = rng.lognormal(size=n)
    b = w * rng.normal(size=n)
    b[-n // 3 :] += 4 * w[-n // 3 :]
    w.setflags(write=False)
    b.setflags(write=False)
    p = 8.25
    refs = [0.0]
    last = [0]
    for i in range(1, n + 1):
        weight = np.cumsum(w[:i][::-1])[::-1]
        total = np.cumsum(b[:i][::-1])[::-1]
        scores = total**2 / (2 * weight) - p + refs
        k = int(np.argmax(scores))
        refs.append(scores[k])
        last.append(k)
    path = []
    j = n
    while j and len(path) < n - 1:
        path.append(j)
        j = last[j]
    expected = np.array([0, *path[::-1]], dtype=np.int64)
    actual = _native.bayesian_measures(w, b, p)
    assert actual.dtype == expected.dtype and actual.shape == expected.shape
    assert actual.tobytes() == expected.tobytes()
    assert not w.flags.writeable and not b.flags.writeable
