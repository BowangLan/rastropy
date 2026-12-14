"""Integration regression sources; require a separately built Source41 native.

The implementation installs no hooks. Pytest spies below only observe routing
and are restored by pytest; these tests have not been executed in this bundle.
"""

import astropy.cosmology as reference
import astropy.units as u
import numpy as np
import pytest
from astropy.cosmology import units as cu
from numpy.testing import assert_allclose, assert_array_equal

from rastropy import _native
from rastropy import cosmology as fast
from rastropy._config import capture_dispatch, use_backend

NAMES = ("Planck13", "Planck15", "Planck18", "WMAP1", "WMAP3", "WMAP5", "WMAP7", "WMAP9")
N = 4096


def assert_quantity(actual, expected):
    assert type(actual) is type(expected)
    assert actual.unit == expected.unit
    assert actual.shape == expected.shape and actual.dtype == expected.dtype
    a, b = actual.value, expected.value
    assert_array_equal(np.isfinite(a), np.isfinite(b))
    assert_array_equal(a == 0, b == 0)
    assert_array_equal(np.signbit(a[b == 0]), np.signbit(b[b == 0]))
    nonzero = np.isfinite(b) & (b != 0)
    assert_array_equal(np.signbit(a[nonzero]), np.signbit(b[nonzero]))
    assert_allclose(a, b, rtol=2e-11, atol=2e-8, equal_nan=True)


def arguments(model, left, right, lookback):
    info = model._nu_info
    if info.has_massive_nu:
        gamma, neff, massless = model.Ogamma0, info.neff_per_nu, info.n_massless_nu
        nu_y = np.require(info.nu_y, dtype=np.float64, requirements=["C", "A"])
    else:
        gamma, neff, massless = model.Ogamma0 + model.Onu0, 0.0, 0
        nu_y = np.empty(0, dtype=np.float64)
    return (
        np.require(left, dtype=np.float64, requirements=["C", "A"]),
        np.require(right, dtype=np.float64, requirements=["C", "A"]),
        model.Om0,
        model.Ode0,
        float(gamma),
        float(neff),
        massless,
        nu_y,
        fast._NODES,
        fast._WEIGHTS,
        lookback,
    )


@pytest.fixture
def routing(monkeypatch):
    monkeypatch.delenv("RASTROPY_DISABLE_ACCELERATION", raising=False)
    original, realization = _native.flcdm_integrals, _native.flcdm_realization_integrals
    calls = {"old": [], "new": []}

    def old(*args):
        calls["old"].append(args[-1])
        return original(*args)

    def new(*args):
        result, counts = realization(*args)
        calls["new"].append(dict(counts))
        return result, counts

    monkeypatch.setattr(_native, "flcdm_integrals", old)
    monkeypatch.setattr(_native, "flcdm_realization_integrals", new)
    return calls


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("method", ["comoving_distance", "lookback_time", "age"])
def test_public_eight_realizations_route_to_new_entry_with_original_units(name, method, routing):
    z = np.linspace(0, 4, N)
    before = z.copy()
    with use_backend("auto"):
        actual = getattr(getattr(fast, name), method)(z)
    expected = getattr(getattr(reference, name), method)(z)
    assert_quantity(actual, expected)
    assert_array_equal(z, before)
    assert not routing["old"] and len(routing["new"]) == 1
    count = routing["new"][0]
    assert count["supported_physics_key"] and count["rows"] == N
    assert count["setup_attempts"] == 1 and count["setup_integrand_samples"] == 49
    assert count["chebyshev_rows"] == N - 1 and count["equal_rows"] == 1
    assert count["quadrature_rows"] == count["tiny_interval_rows"] == 0


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("lookback", [False, True])
def test_new_entry_counts_equal_tiny_reverse_and_preserves_old_11_arg_control(name, lookback):
    model = getattr(fast, name)
    a = np.resize(np.array([0.0, 0.0, 0.25, 3.0, 1.0, 1.0, np.nextafter(0.0, 1.0), 2.0]), N)
    b = np.resize(
        np.array(
            [
                4.0,
                np.nextafter(0.0, 1.0),
                3.0,
                0.25,
                1.0,
                np.nextafter(1.0, np.inf),
                0.0,
                2.0 + 1e-12,
            ]
        ),
        N,
    )
    args = arguments(model, a, b, lookback)
    old = _native.flcdm_integrals(*args)
    actual, count = _native.flcdm_realization_integrals(
        *args, list(fast._realization_integral_key(model)), True
    )
    width = np.abs(b - a)
    equal = a == b
    tiny = width <= 64 * np.finfo(np.float64).eps * np.maximum(1, np.maximum(np.abs(a), np.abs(b)))
    for value in (a, b, width):
        tiny |= (np.abs(value) > 0) & (np.abs(value) < np.finfo(np.float64).tiny)
    assert count["equal_rows"] == int(equal.sum())
    assert count["tiny_interval_rows"] == count["quadrature_rows"] == int((tiny & ~equal).sum())
    assert count["chebyshev_rows"] == int((~tiny & ~equal).sum()) > 0
    assert count["nonfinite_or_wrong_sign_rows"] == 0 and not count["setup_failed"]
    assert_array_equal(actual == 0, old == 0)
    assert_array_equal(np.signbit(actual), np.signbit(old))
    # The original fallback expression/order remains exact for tiny/equal rows.
    assert_array_equal(actual[tiny].view(np.uint64), old[tiny].view(np.uint64))
    scale = model.hubble_time.value if lookback else model.hubble_distance.value
    assert_allclose(actual * scale, old * scale, rtol=2e-11, atol=2e-8)
    control, control_count = _native.flcdm_realization_integrals(
        *args, list(fast._realization_integral_key(model)), False
    )
    assert_array_equal(control.view(np.uint64), old.view(np.uint64))
    assert control_count["chebyshev_rows"] == control_count["setup_attempts"] == 0


@pytest.mark.parametrize(
    "size,old_calls,new_calls", [(31, 0, 0), (32, 1, 0), (4095, 1, 0), (4096, 0, 1)]
)
def test_size_boundary_preserves_existing_small_array_dispatch(size, old_calls, new_calls, routing):
    z = np.linspace(0.01, 4, size)
    assert_quantity(fast.Planck18.comoving_distance(z), reference.Planck18.comoving_distance(z))
    assert len(routing["old"]) == old_calls and len(routing["new"]) == new_calls


@pytest.mark.parametrize("signed_zero", [False, True])
def test_noncanonical_hubble_or_signed_zero_key_keeps_old_builtin(signed_zero, routing):
    model = (
        fast.Planck18.clone(m_nu=np.array([-0.0, 0.0, 0.06]) * u.eV)
        if signed_zero
        else fast.Planck18.clone(H0=70)
    )
    if signed_zero:
        assert np.signbit(model.m_nu.value[0])
    z = np.linspace(0.01, 4, N)
    assert_quantity(
        model.comoving_distance(z),
        reference.FlatLambdaCDM(**dict(model.parameters)).comoving_distance(z),
    )
    assert len(routing["old"]) == 1 and not routing["new"]


@pytest.mark.parametrize("kind", ["broadcast", "redshift", "dimensionless", "strided"])
def test_large_public_broadcast_quantities_and_noncontiguous_forms(kind, routing):
    left, right = np.linspace(0, 4, 64)[:, None], np.linspace(0, 4, 64)[None, :]
    if kind == "redshift":
        left, right = left * cu.redshift, right * cu.redshift
    elif kind == "dimensionless":
        left, right = left * u.dimensionless_unscaled, right * u.dimensionless_unscaled
    elif kind == "strided":
        left, right = np.linspace(0.01, 3.99, N * 2)[::2], np.linspace(4, 0, N * 2)[1::2]
        assert not left.flags.c_contiguous and not right.flags.c_contiguous
    before = [np.asarray(value).tobytes() for value in (left, right)]
    assert_quantity(
        fast.Planck18.comoving_distance(left, right),
        reference.Planck18.comoving_distance(left, right),
    )
    assert [np.asarray(value).tobytes() for value in (left, right)] == before
    if kind == "strided":
        assert len(routing["new"]) == 1 and not routing["old"]
        assert routing["new"][0]["rows"] == N
    else:
        assert not routing["new"] and not routing["old"]
        with capture_dispatch() as dispatch:
            actual = fast.Planck18.comoving_distance(left, right)
        expected = reference.Planck18.comoving_distance(left, right)
        assert_array_equal(actual.value.view(np.uint64), expected.value.view(np.uint64))
        assert actual.value.strides == expected.value.strides
        assert all(
            actual.value.flags[name] == expected.value.flags[name]
            for name in (
                "C_CONTIGUOUS",
                "F_CONTIGUOUS",
                "OWNDATA",
                "WRITEABLE",
                "ALIGNED",
                "WRITEBACKIFCOPY",
            )
        )
        assert dispatch and all(key[1] == "astropy" for key in dispatch)


def test_unsupported_input_policy_and_broadcast_failure_never_select_new_entry(routing):
    with use_backend("astropy"):
        assert_quantity(
            fast.Planck18.comoving_distance(np.linspace(0, 4, N)),
            reference.Planck18.comoving_distance(np.linspace(0, 4, N)),
        )
    with np.errstate(invalid="raise"):
        assert_quantity(
            fast.Planck18.comoving_distance(np.linspace(0.01, 4, N)),
            reference.Planck18.comoving_distance(np.linspace(0.01, 4, N)),
        )
    for values in ((np.ones((64, 2)), np.ones((63,))), (np.arange(N) * u.m,)):
        outcomes = []
        for model in (reference.Planck18, fast.Planck18):
            try:
                model.comoving_distance(*values)
            except Exception as exc:
                outcomes.append((type(exc), str(exc)))
            else:
                pytest.fail("declared invalid input unexpectedly succeeded")
        assert outcomes[0] == outcomes[1]
    assert not routing["new"] and not routing["old"]


def test_large_age_keeps_scalar_anchor_and_public_dispatch_events(routing):
    z = np.linspace(0, 4, N)
    with capture_dispatch() as audit:
        age = fast.Planck18.age(z)
        lookback = fast.Planck18.lookback_time(z)
    assert_quantity(age, reference.Planck18.age(z))
    assert_allclose((age + lookback).value, reference.Planck18.age(0).value, rtol=2e-11)
    assert audit[("cosmology.FlatLambdaCDM.age.anchor", "astropy", "reference scalar age(0)")] == 1
    assert audit[("cosmology.FlatLambdaCDM.age", "rust", "Astropy scalar age(0) anchor")] == 1
    assert audit[("cosmology.FlatLambdaCDM.lookback_time", "rust", "")] == 1
    assert len(audit) == 3 and len(routing["new"]) == 2 and not routing["old"]
