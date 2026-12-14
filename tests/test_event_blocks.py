"""Exact boundary selection and original-import behavior of Poisson pruning."""

import inspect
import pickle
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context

import numpy as np
import pytest
from astropy import stats
from astropy.stats import Events, bayesian_blocks, calculate_bin_edges, histogram
from astropy.stats.bayesian_blocks import bayesian_blocks as deep_blocks

import rastropy as r
import rastropy.stats as fast
from rastropy import _native
from rastropy.stats import _events


def state(a):
    return (type(a), a.dtype.str, a.shape, a.strides, a.flags.num, a.base is None, a.tobytes())


def capture(fn, times, counts, options):
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        try:
            result = ("ok", state(fn(times, x=counts, **options)))
        except (ValueError, TypeError, IndexError, FloatingPointError) as exc:
            result = (type(exc), str(exc))
    return (
        result,
        [(w.category, str(w.message)) for w in seen],
        state(times),
        (state(counts) if counts is not None else None),
    )


def check(times, counts=None, **kwargs):
    def run(fn):
        arr = None if counts is None else counts.copy()
        if arr is not None:
            arr.flags.writeable = counts.flags.writeable
        return capture(fn, times, arr, kwargs)

    before = state(times)
    expected = run(bayesian_blocks)
    assert state(times) == before
    with r.capture_dispatch() as calls:
        assert run(fast.bayesian_blocks) == expected
        with r.accelerate_bayesian_blocks():
            assert run(deep_blocks) == expected
    assert state(times) == before
    return sum(v for (_, backend, _), v in calls.items() if backend == "rust")


@pytest.mark.parametrize("seed", range(16))
@pytest.mark.parametrize(
    "scenario", ["gaps", "quantized", "counts", "zero", "large_offset", "weights"]
)
def test_unequal_exposure_prefixes(seed, scenario):
    rng = np.random.default_rng(seed)
    n = 64 + seed * 7
    steps = rng.exponential(size=n)
    steps[::13] *= 1.0e3
    t = steps.cumsum()
    x = None
    if scenario == "gaps":
        t = t * rng.choice([1e-70, 1e-9, 1e62])
    elif scenario == "quantized":
        t = np.round(t)
    elif scenario == "large_offset":
        t += 2**45
    elif scenario == "counts":
        x = rng.integers(0, 20, size=n).astype(">i4")
    elif scenario == "zero":
        x = np.full(n, -0.0)
        x[::8] = rng.integers(0, 2**18, size=len(x[::8]))
    elif scenario == "weights":
        x = np.full(n, 1.0, dtype=np.float64)
        x[n // 2 :] = 20
    order = rng.permutation(n)
    raw = np.repeat(t[order], 2).astype(">f8")
    raw.flags.writeable = False
    routes = check(
        raw[::2], None if x is None else x[order], ncp_prior=[0.01, 3.0, 8.0, 100.0][seed % 4]
    )
    if scenario in ("counts", "gaps", "weights") and seed % 4 >= 1:
        assert routes == 2


@pytest.mark.parametrize("n", [32, 64, 128])
@pytest.mark.parametrize("shift", [-1e-8, -1.0, 0.0, 1.0, 1e-8])
def test_decision_on_both_sides_of_exact_prior_boundary(n, shift):
    t = np.arange(n, dtype=float)
    x = np.repeat([1.0, 4.0], n // 2)
    f = Events().fitness(
        np.array([x.sum(), x[: n // 2].sum(), x[n // 2 :].sum()]),
        np.array([n - 1, (n - 1) / 2, (n - 1) / 2]),
    )
    pivot = f[1] + f[2] - f[0]
    prior = np.nextafter(pivot, np.copysign(np.inf, shift)) if abs(shift) == 1 else pivot + shift
    routes = check(t, x, ncp_prior=prior)
    if abs(shift) == 1e-8:
        assert routes == 2
        assert len(bayesian_blocks(t, x, ncp_prior=prior)) == (3 if shift < 0 else 2)
    else:
        assert routes == 0


@pytest.mark.parametrize(
    "prior",
    [
        {"ncp_prior": 0.0},
        {"p0": 0.0},
        {"p0": 1e-320},
        {"gamma": -1.0},
        {"ncp_prior": None, "p0": None},
        {"ncp_prior": -1.0},
        {"ncp_prior": np.nan},
        {"ncp_prior": np.float32(3.0)},
        {"gamma": np.float32(0.01)},
        {"p0": 0.02, "gamma": 0.04, "ncp_prior": 2},
        {"p0": "invalid"},
        {"ncp_prior": np.array([2.0])},
        {"bad": 0.2},
    ],
)
def test_prior_precedence_errors_and_warning_multiplicity(prior):
    check(np.arange(64.0), **prior)


def test_edge_order_and_filtering_with_original_aliases():
    rng = np.random.default_rng(52)
    x = np.r_[rng.normal(size=620), rng.normal(5.0, 0.1, 404)].reshape(32, 32)
    before = state(x)
    kwargs = {"bins": "blocks", "range": (-2.0, 5.5)}
    expected = tuple(map(state, histogram(x, **kwargs)))
    assert state(calculate_bin_edges(x, **kwargs)) == expected[1]
    with r.capture_dispatch() as calls, r.accelerate_bayesian_blocks():
        assert tuple(map(state, histogram(x, **kwargs))) == expected
        assert state(calculate_bin_edges(x, **kwargs)) == expected[1]
        assert tuple(map(state, fast.histogram(x, **kwargs))) == expected
    assert calls["stats.bayesian_blocks", "rust", ""] == 3
    assert state(x) == before


def test_two_million_rows_real_reference_on_aggregated_counts():
    # Duplicate resolution happens inside Astropy. Hundreds of distinct
    # times allow the full oracle to run even at the admission boundary.
    stamps = np.resize(np.arange(213, dtype=">i4"), 2_000_000)
    expected = bayesian_blocks(stamps)
    with r.capture_dispatch() as calls, r.accelerate_bayesian_blocks():
        assert state(bayesian_blocks(stamps)) == state(expected)
        assert state(fast.bayesian_blocks(stamps)) == state(expected)
        larger = np.append(stamps, 213)
        assert state(bayesian_blocks(larger)) == state(expected_larger(larger))
    assert calls["stats.bayesian_blocks", "rust", ""] == 2


def expected_larger(t):
    with r.use_backend("astropy"):
        return stats.bayesian_blocks(t)


def test_alias_preserves_inheritance_and_restores_on_failure():
    initial = Events.fit
    assert "fit" not in vars(Events)
    t = np.arange(72.0)
    model = Events(p0=0.025)
    expected = state(model.fit(t))
    with pytest.raises(RuntimeError, match="exit"), r.capture_dispatch() as calls:
        with r.accelerate_bayesian_blocks():
            assert inspect.signature(Events.fit) == inspect.signature(initial)
            assert stats.bayesian_blocks is bayesian_blocks is deep_blocks
            saved = model.fit
            copied = copy_context()
            with r.accelerate_bayesian_blocks():
                assert state(model.fit(t)) == expected
            assert state(Context().run(saved, t)) == expected
            with r.use_backend("astropy"):
                assert state(saved(t)) == expected
            with ThreadPoolExecutor(max_workers=1) as pool:
                assert state(pool.submit(copied.run, saved, t).result()) == expected
                with pytest.raises(RuntimeError, match="main thread"):
                    pool.submit(lambda: r.accelerate_bayesian_blocks().__enter__()).result()
            raise RuntimeError("exit")
    assert calls["stats.bayesian_blocks", "rust", ""] == 1
    assert Events.fit is initial and "fit" not in vars(Events)
    assert state(copied.run(saved, t)) == expected
    assert vars(model) == dict(p0=0.025, gamma=None, ncp_prior=None)
    assert pickle.loads(pickle.dumps(fast.bayesian_blocks)) is fast.bayesian_blocks


def test_scoped_drift_and_custom_fitness(monkeypatch):
    t = np.arange(60.0)

    class Custom(Events):
        count = 0

        def fitness(self, N_k, T_k):
            self.count += 1
            return super().fitness(N_k, T_k)

    expected = state(Events().fit(t))
    model = Custom()
    with r.capture_dispatch() as calls, r.accelerate_bayesian_blocks():
        assert state(bayesian_blocks(t, fitness=model)) == expected
        assert model.count == len(t)
        with monkeypatch.context() as change:
            change.setattr(_native, "bayesian_events", lambda *a: pytest.fail("stale kernel"))
            assert state(bayesian_blocks(t)) == expected
            assert state(fast.bayesian_blocks(t)) == expected
        with monkeypatch.context() as change:
            change.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
            assert state(bayesian_blocks(t)) == expected
        with np.errstate(invalid="raise"):
            assert state(bayesian_blocks(t)) == expected
    assert all(event[1] != "rust" for event in calls)

    def marker(*args):
        return "foreign"

    try:
        with r.accelerate_bayesian_blocks():
            Events.fit = marker
        assert Events.fit is marker
    finally:
        del Events.fit


def test_preflight_fallback_keeps_reference_mutation_and_exceptions():
    t = np.arange(48.0)
    counts = np.ones_like(t)
    counts[::5] = -0.0
    check(np.repeat(t, 2)[::2], counts)
    check(np.repeat(t[:24], 2), counts)
    counts.flags.writeable = False
    assert check(t, counts) == 0
    check(t, np.full(48, 1.0e300))
    check(t, np.full(48, 2**48, dtype=np.uint64))
    check(np.arange(48.0) * 1e-110)
    assert not _events._admit(Events(), t, None, 1.0)
    assert not _events._admit(Events(), t, np.zeros((2, 24)), None)
