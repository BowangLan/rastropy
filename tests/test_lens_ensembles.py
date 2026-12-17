"""Differential tests at the emcee proposal and sampler boundaries."""

import inspect
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from contextvars import copy_context

import numpy as np
import pytest

import rastropy as rt

pytest.importorskip("hierarc")
import emcee  # noqa: E402
from hierarc.Likelihood.cosmo_likelihood import CosmoLikelihood  # noqa: E402

from rastropy import _lens_ensembles as impl  # noqa: E402
from rastropy import _native  # noqa: E402

FAST = (impl._OP, "rust", "flat lens ensemble")
SLOW = (impl._OP, "emcee", "reference")


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.delenv("RASTROPY_DISABLE_ACCELERATION", raising=False)
    original = emcee.EnsembleSampler.compute_log_prob
    before = np.random.get_state()
    np.random.seed(41)
    try:
        yield
    finally:
        np.random.set_state(before)
        assert emcee.EnsembleSampler.compute_log_prob is original


def make(n=256, count=32, lenses=1, repeat_redshifts=False):
    rng = np.random.default_rng(765)
    kwargs = [
        dict(
            z_lens=0.25 + i * 0.1,
            z_source=1.4 + i * 0.15,
            likelihood_type="DdtDdKDE",
            dd_samples=rng.normal(1100.0, 650.0, n),
            ddt_samples=rng.normal(2100.0, 1200.0, n),
            bandwidth=2,
        )
        for index in range(lenses)
        for i in [index % 4 if repeat_redshifts else index]
    ]
    bounds = dict(
        kwargs_lower_cosmo=dict(h0=1, om=0),
        kwargs_upper_cosmo=dict(h0=200, om=1),
        kwargs_fixed_cosmo={},
        kwargs_lower_lens={},
        kwargs_upper_lens={},
        kwargs_fixed_lens={},
        kwargs_lower_kin={},
        kwargs_upper_kin={},
        kwargs_fixed_kin={},
    )
    chain = CosmoLikelihood(kwargs, "FLCDM", bounds, num_redshift_interp=count)
    return emcee.EnsembleSampler(16, 2, chain.likelihood)


def data(s):
    chain = s.log_prob_fn.f.__self__
    lens = chain._likelihoodLensSample._lens_list[-1]
    return chain, lens, lens._lens_type._kde_likelihood._PDF_kernel


def coords(n=5):
    return np.random.default_rng(412).normal([70, 0.3], [3.0, 0.04], size=(n, 2))


def bits(x):
    return x.dtype.str, x.shape, x.strides, x.flags.writeable, x.tobytes()


def state(rng):
    kind, arr, pos, cached, value = rng
    return kind, arr.tobytes(), pos, cached, value.hex()


def observe(s, p):
    with warnings.catch_warnings(record=True) as messages:
        warnings.simplefilter("always")
        try:
            scores, blob = s.compute_log_prob(p)
            outcome = bits(scores), blob
        except Exception as e:
            outcome = type(e), str(e)
    return outcome, [(m.category, str(m.message)) for m in messages], state(np.random.get_state())


def compare(s, p, workers=1, fast=True):
    before = np.random.get_state()
    frozen = bits(p)
    rng = state(s.random_state)
    with rt.use_backend("astropy"):
        expected = observe(s, p)
    np.random.set_state(before)
    with rt.capture_dispatch() as calls, rt.accelerate_lens_ensembles(workers=workers):
        actual = observe(s, p)
    assert actual == expected
    assert calls == {(FAST if fast else SLOW): 1}
    assert state(s.random_state) == rng and bits(p) == frozen
    return actual


@pytest.mark.parametrize("workers", [1, 2, 3, 4, 8])
@pytest.mark.parametrize("n", [1, 7, 17])
def test_unbalanced_chunks_and_cached_gaussian(workers, n):
    assert impl._standard() and impl._live()
    np.random.normal()
    p = coords(n)
    p.flags.writeable = False
    compare(make(lenses=3), p, workers)


@pytest.mark.parametrize("n", [127, 128, 129, 65536, 65537])
def test_density_sizes(n):
    compare(make(n=n), coords(2), fast=n >= 128)


@pytest.mark.parametrize("count", [15, 16, 100, 4095, 4096])
def test_grid_sizes(count):
    compare(make(count=count), coords(1), fast=16 <= count <= 4095)


def test_bounds_rejections_and_reversed_proposals():
    s = make()
    p = np.array([[69.0, 0], [210.0, 0.5], [70.0, 1], [200.0, 0.1], [72, 1.1]])
    compare(s, p, 2)
    compare(s, p[::-1].copy(), 3)
    compare(s, p[1::3].copy(), fast=False)
    compare(s, np.full((1025, 2), -1.0), fast=False)


@pytest.mark.parametrize("n", [1024, 1025])
def test_mask_rank_at_batch_limit(n):
    # Keep the same proposals in the same four positions across the cutoff.
    p = np.full((n, 2), -1.0)
    p[[0, 127, 128, 1023]] = coords(4)
    compare(make(), p, workers=8, fast=n == 1024)


def test_all_rows_at_batch_limit():
    # Compare to one direct evaluation per distinct row and independently
    # advance RandomState for each repetition. No new proposal is drawn.
    s = make(lenses=2)
    p = np.tile(coords(8), (128, 1))
    np.random.normal()
    before = np.random.get_state()
    scores, blob = s.compute_log_prob(p[:8])
    assert blob is None and np.isfinite(scores).all()
    for _ in range((1024 - 8) * 2):
        np.random.normal(1, 0)
        np.random.normal(loc=1, scale=0)
    expected = state(np.random.get_state())
    np.random.set_state(before)
    with rt.capture_dispatch() as calls, rt.accelerate_lens_ensembles(workers=7):
        (output, blob), messages, observed = observe(s, p)
    assert calls == {FAST: 1}
    assert observed == expected and not messages and blob is None
    assert output == bits(np.tile(scores, 128))


@pytest.mark.parametrize("lenses", [4, 5, 32, 33])
def test_eviction_and_lens_limit(lenses):
    # Vary the samples while keeping all densities away from underflow.
    s = make(lenses=lenses, repeat_redshifts=True)
    p = coords(3)
    with rt.accelerate_lens_ensembles(workers=3):
        first = compare(s, p, fast=lenses <= 32)[0]
        _, _, pdf = data(s)
        pdf.dataset[0] += 15
        assert compare(s, p, fast=lenses <= 32)[0] != first


def test_many_lenses_with_underflow():
    # Several distant lenses lie outside the sample support. Defer the
    # entire batch and preserve overflow warnings and infinite totals.
    (output, blob), messages, _ = compare(make(lenses=32), coords(3), workers=3, fast=False)
    assert output == bits(np.full(3, -np.inf)) and blob is None
    assert any("divide by zero" in message for _, message in messages)


def test_mixed_proposals_on_both_sides_of_limits():
    s = make()
    p = np.array([[70, 0], [70, 1], [200, 0.3], [69, 0.35]], dtype="f8")
    lo = np.nextafter(p, -np.inf)
    hi = np.nextafter(p, np.inf)
    coords_with_edges = np.vstack((lo, p, hi))
    compare(s, coords_with_edges, workers=5)
    with np.errstate(over="raise"):
        compare(s, coords_with_edges, fast=False)


def test_pool_map_is_observable():
    visited = []

    class Pool:
        def map(self, fn, values):
            visited.append(bits(values))
            return list(map(fn, values))

    s = make()
    s.pool = Pool()
    p = coords(3)
    compare(s, p, workers=2, fast=False)
    assert visited == [bits(p), bits(p)]


def test_live_sample_factor_weight_and_lens_updates_in_one_scope():
    s, p = make(lenses=2), coords(5)
    chain, lens, pdf = data(s)
    alias = pdf.dataset.T
    with rt.accelerate_lens_ensembles(workers=2):
        last = compare(s, p)[0]
        alias[1, 0] += 125
        assert last != (sample := compare(s, p)[0])
        pdf.cho_cov[1, 0] += 35.0
        assert sample != (factor := compare(s, p)[0])
        pdf._weights[:5] *= 0.5
        assert factor != (weighted := compare(s, p)[0])
        lens._z_lens += 0.05
        assert weighted != compare(s, p)[0]
        chain._upper_limit[0] = 69
        compare(s, np.array([[70.0, 0.3], [69.0, 0.2]]))
        chain.param._lens_param._kwargs_fixed["lambda_mst"] = 0.97
        compare(s, p[:2], fast=False)


@pytest.mark.parametrize(
    "which",
    [
        "float32",
        "fortran",
        "nan",
        "inf",
        "interpolate",
        "name",
        "low_samples",
        "callback",
        "weights",
        "override",
        "late_decline",
        "bad_grid",
        "prior_error",
        "singular",
    ],
)
def test_original_failures_and_delegation(which):
    s, p = make(lenses=2), coords(2)
    chain, lens, pdf = data(s)
    if which == "float32":
        p = p.astype("f4")
    elif which == "fortran":
        p = np.asfortranarray(p)
    elif which == "nan":
        p[1, 0] = np.nan
    elif which == "inf":
        p[0, 1] = np.inf
    elif which == "interpolate":
        chain._interpolate_cosmo = False
    elif which == "name":
        s.params_are_named = True
        s.parameter_names = {"h0": 0, "om": 1}
    elif which == "low_samples":
        pdf.dataset.flags.writeable = False
    elif which == "callback":
        lens.draw_source = lambda **kw: 0.0
    elif which == "weights":
        pdf._weights[2] = -0.1
    elif which == "override":
        chain.cosmo_instance = lambda kw: 0
    elif which == "late_decline":
        # Second lens underflows after the first passed all native guards.
        pdf.dataset[0] += 1e9
    elif which == "bad_grid":
        chain._z_max = 0.5
    elif which == "prior_error":
        chain._prior_add = True
        chain._custom_prior = lambda *a: 1 / 0
    elif which == "singular":
        pdf.cho_cov[1, 1] = 0
    outcome, messages, _ = compare(s, p, workers=2, fast=False)
    if which in ("nan", "inf", "override", "prior_error", "singular"):
        assert isinstance(outcome[0], type) and issubclass(outcome[0], Exception)
    if which == "late_decline":
        assert any("divide by zero" in m[1] for m in messages)


@pytest.mark.parametrize("workers", [1, 3])
def test_chain_state_and_continuation(workers):
    start = np.random.get_state()
    p = coords(16)

    def run(ctx):
        np.random.set_state(start)
        s = make()
        with ctx:
            first = s.run_mcmc(p, 2)
        final = s.run_mcmc(None, 1)
        return (
            bits(first.coords),
            bits(final.coords),
            bits(s.get_chain()),
            bits(s.get_log_prob()),
            bits(s.acceptance_fraction),
            state(s.random_state),
            state(np.random.get_state()),
        )

    reference = run(nullcontext())
    with rt.capture_dispatch() as calls:
        assert run(rt.accelerate_lens_ensembles(workers=workers)) == reference
    assert calls == {FAST: 5}


def test_thread_context_overrides_and_unwind(monkeypatch):
    s, p = make(), coords(1)
    before = s.compute_log_prob
    with (
        pytest.raises(RuntimeError),
        rt.capture_dispatch() as calls,
        rt.accelerate_lens_ensembles(),
    ):
        retained = s.compute_log_prob
        assert inspect.signature(retained) == inspect.signature(before)
        expected = before(p)[0].tobytes()
        with rt.accelerate_lens_ensembles():
            assert retained(p)[0].tobytes() == expected
        with ThreadPoolExecutor(max_workers=1) as pool:
            assert pool.submit(copy_context().run, retained, p).result()[0].tobytes() == expected
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "1")
        assert retained(p)[0].tobytes() == expected
        raise RuntimeError
    assert calls == {FAST: 1}
    with rt.capture_dispatch() as calls:
        retained(p)
    assert not calls


@pytest.mark.parametrize("workers", [0, 9, True, 1.5, None])
def test_worker_count(workers):
    with pytest.raises(ValueError), rt.accelerate_lens_ensembles(workers=workers):
        pass


def test_native_rejects_whole_batch():
    pool = _native.LensWorkers(2)
    q = coords(3)
    for bad in (0, 9):
        with pytest.raises(ValueError):
            _native.LensWorkers(bad)
    for x in [np.array([0.0, 1.0]), np.linspace(1, 2, 32), np.zeros(65)]:
        assert _native.ensemble_grids(x, q, np.array([[0.2, 0.4, 0.1]]), pool) is None
    q[-1, 1] = np.nan
    assert (
        _native.ensemble_grids(np.linspace(0, 1, 32), q, np.array([[0.2, 0.4, 0.1]]), pool) is None
    )
    assert _native.ensemble_density(np.ones((128, 2)), np.ones(128), q, [1.0, 1.0], pool) is None
