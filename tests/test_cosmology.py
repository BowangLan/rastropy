"""Differential contract for bounded Rust FlatwCDM distance quadrature."""

import pickle
import warnings

import astropy.cosmology as reference
import astropy.units as u
import numpy as np
import pytest
from astropy.cosmology import units as cu
from hypothesis import given, settings
from hypothesis import strategies as st
from numpy.testing import assert_allclose

from rastropy.cosmology import FlatwCDM

RTOL = 2e-11
ATOL = 2e-8  # Mpc (or the corresponding numeric observable's unit)


def pair(**kwargs):
    params = dict(H0=70, Om0=0.3, w0=-0.9, name="survey", meta={"observer": "A"})
    params.update(kwargs)
    return FlatwCDM(**params), reference.FlatwCDM(**params)


def equal_quantity(actual, expected, rtol=RTOL):
    assert isinstance(actual, u.Quantity)
    assert actual.unit == expected.unit
    assert actual.shape == expected.shape
    assert actual.dtype == expected.dtype
    assert_allclose(actual.value, expected.value, rtol=rtol, atol=ATOL, equal_nan=True)


@pytest.mark.parametrize("dtype", [np.int32, np.int64, np.float32, np.float64])
@pytest.mark.parametrize("shape", [(0,), (), (3,), (32,), (5, 7), (2, 4, 5)])
def test_shapes_dtype_and_inputs_unchanged(dtype, shape):
    c, r = pair()
    size = int(np.prod(shape)) if shape else 1
    z = np.linspace(0, 4, size).reshape(shape).astype(dtype)
    original = z.copy()
    if size == 0:
        for model in (c, r):
            with pytest.raises(ValueError, match="size 0 inputs"):
                model.comoving_distance(z)
    else:
        equal_quantity(c.comoving_distance(z), r.comoving_distance(z))
    np.testing.assert_array_equal(z, original)


@pytest.mark.parametrize("om", [0.1, 0.3, 1.0])
@pytest.mark.parametrize("w", [-1.5, -1.0, -0.3])
def test_parameter_box_corners_and_boundaries(om, w):
    c, r = pair(Om0=om, w0=w)
    z = np.concatenate(([0, np.nextafter(0.0, 1.0), 1e-12], np.linspace(0, 4, 93)))
    equal_quantity(c.comoving_distance(z), r.comoving_distance(z))


@given(
    om=st.floats(0.1, 1, allow_nan=False, allow_infinity=False),
    w=st.floats(-1.5, -0.3, allow_nan=False, allow_infinity=False),
    seed=st.integers(0, 2**32 - 1),
)
@settings(max_examples=35, deadline=None)
def test_random_models_and_redshifts(om, w, seed):
    c, r = pair(Om0=om, w0=w)
    z = np.random.default_rng(seed).uniform(0, 4, (5, 9))
    equal_quantity(c.comoving_distance(z), r.comoving_distance(z))


@pytest.mark.parametrize(
    "method",
    [
        "comoving_distance",
        "comoving_transverse_distance",
        "angular_diameter_distance",
        "luminosity_distance",
        "distmod",
        "comoving_volume",
        "differential_comoving_volume",
        "kpc_comoving_per_arcmin",
        "kpc_proper_per_arcmin",
        "arcsec_per_kpc_comoving",
        "arcsec_per_kpc_proper",
        "lookback_time",
        "age",
        "H",
        "critical_density",
    ],
)
def test_downstream_observables(method):
    c, r = pair()
    z = np.linspace(0.01, 4, 64)
    equal_quantity(
        getattr(c, method)(z),
        getattr(r, method)(z),
        rtol=6e-11 if method == "comoving_volume" else RTOL,
    )


@pytest.mark.parametrize("quantity", [True, False])
def test_pair_broadcast_and_reversed_intervals(quantity):
    c, r = pair()
    left = np.linspace(0.0, 3.5, 8)[:, None]
    right = np.linspace(0.0, 4, 9)[None, :]
    if quantity:
        left, right = left * cu.redshift, right * cu.redshift
    equal_quantity(c.comoving_distance(left, right), r.comoving_distance(left, right))
    equal_quantity(
        c.angular_diameter_distance_z1z2(left, right), r.angular_diameter_distance_z1z2(left, right)
    )


def test_nearby_intervals_and_noncontiguous_inputs():
    c, r = pair()
    left = np.linspace(0, 4, 256)[::2]
    right = np.minimum(4, left + 1e-11)
    equal_quantity(c.comoving_distance(left, right), r.comoving_distance(left, right))
    equal_quantity(c.comoving_distance(left, left), r.comoving_distance(left, left))


@pytest.mark.parametrize(
    "params",
    [
        {"Tcmb0": 2.725},
        {"Om0": 0.01},
        {"Om0": 1.1},
        {"w0": -2.01},
        {"w0": 0},
        {"Tcmb0": 2.725, "m_nu": [0.0, 0.05, 0.1] * u.eV},
    ],
)
def test_fallback_models(params):
    c, r = pair(**params)
    equal_quantity(
        c.comoving_distance(np.linspace(0, 4, 64)), r.comoving_distance(np.linspace(0, 4, 64))
    )


@pytest.mark.parametrize(
    "z",
    [
        np.linspace(-0.5, 20, 33),
        np.linspace(0, 21, 33),
        np.array([np.nan] * 32),
        np.array([np.inf] * 32),
        ["bad"] * 32,
        np.arange(32) * u.m,
        np.ma.array(np.linspace(0, 10, 32), mask=np.arange(32) % 5 == 0),
    ],
)
def test_fallback_results_errors_and_warnings(z):
    c, r = pair()
    outcomes = []
    for model in (r, c):
        with warnings.catch_warnings(record=True) as captured:
            warnings.simplefilter("always")
            try:
                result = model.comoving_distance(z)
                outcome = (None, result)
            except Exception as exc:
                outcome = (type(exc), str(exc))
        outcomes.append((outcome, [(type(w.message), str(w.message)) for w in captured]))
    (expected, expected_warnings), (actual, actual_warnings) = outcomes
    assert actual_warnings == expected_warnings
    assert actual[0] is expected[0]
    if expected[0] is None:
        equal_quantity(actual[1], expected[1])
    else:
        assert actual[1] == expected[1]


def test_state_clone_serialization_and_no_reference_registry_replacement():
    from astropy.cosmology._src.core import _COSMOLOGY_CLASSES

    c, r = pair()
    assert _COSMOLOGY_CLASSES["FlatwCDM"] is reference.FlatwCDM
    assert repr(c) == repr(r)
    assert str(c) == str(r)
    assert c.parameters == r.parameters
    assert c.meta == r.meta
    clone = c.clone(w0=-1.2)
    assert type(clone) is FlatwCDM
    equal_quantity(
        clone.comoving_distance(np.linspace(0, 4, 32)),
        r.clone(w0=-1.2).comoving_distance(np.linspace(0, 4, 32)),
    )
    assert c.clone() is c
    for restored in [
        pickle.loads(pickle.dumps(c)),
        FlatwCDM.from_format(c.to_format("mapping"), format="mapping"),
        FlatwCDM.from_format(c.to_format("yaml"), format="yaml"),
    ]:
        assert restored.parameters == c.parameters
        equal_quantity(
            restored.comoving_distance(np.linspace(0, 4, 32)),
            r.comoving_distance(np.linspace(0, 4, 32)),
        )


def test_distance_invariants():
    c, _ = pair()
    z = np.linspace(0, 4, 80)
    dc = c.comoving_distance(z)
    assert dc[0].value == 0
    assert np.all(np.diff(dc.value) > 0)
    assert_allclose(c.luminosity_distance(z).value, dc.value * (1 + z), rtol=RTOL)
    assert_allclose(c.angular_diameter_distance(z).value, dc.value / (1 + z), rtol=RTOL)
    # dD_C/dz = D_H/E(z), independently evaluated using a central difference.
    z = np.linspace(0.01, 3.99, 64)
    step = 1e-4
    derivative = (c.comoving_distance(z + step) - c.comoving_distance(z - step)) / (2 * step)
    assert_allclose(derivative.value, c.hubble_distance.value / c.efunc(z), rtol=1e-8)


def test_custom_subclass_is_not_accelerated():
    class Custom(FlatwCDM):
        pass

    c = Custom(70, 0.3, w0=-0.8)
    r = reference.FlatwCDM(70, 0.3, w0=-0.8)
    np.testing.assert_array_equal(
        c.comoving_distance(np.linspace(0, 4, 64)).value,
        r.comoving_distance(np.linspace(0, 4, 64)).value,
    )


def test_keyword_deprecation_warning_is_preserved():
    c, r = pair()
    observed = []
    for model in (c, r):
        with warnings.catch_warnings(record=True) as captured:
            warnings.simplefilter("always")
            model.comoving_distance(z=np.linspace(0, 4, 32))
        observed.append([(type(w.message), str(w.message)) for w in captured])
    assert observed[0] == observed[1]
    assert observed[0]


def test_backend_dispatch_and_forced_reference():
    from rastropy._config import capture_dispatch, use_backend

    c, r = pair()
    z = np.linspace(0, 4, 64)
    with capture_dispatch() as audit:
        accelerated = c.comoving_distance(z)
        with use_backend("astropy"):
            forced = c.comoving_distance(z)
    assert (
        sum(
            count
            for (operation, backend, _), count in audit.items()
            if operation == "cosmology.FlatwCDM.comoving_distance" and backend == "rust"
        )
        == 1
    )
    assert (
        sum(
            count
            for (operation, backend, _), count in audit.items()
            if operation == "cosmology.FlatwCDM.comoving_distance" and backend == "astropy"
        )
        == 1
    )
    np.testing.assert_array_equal(forced.value, r.comoving_distance(z).value)
    equal_quantity(accelerated, forced)


@pytest.mark.parametrize(
    "args",
    [
        (np.zeros((3, 4)), np.zeros(5)),
        (np.full(32, 1 + 2j), None),
        (np.zeros(32, dtype=object), None),
    ],
)
def test_original_failure_or_result_for_unusual_input(args):
    c, r = pair()
    outcomes = []
    for model in (r, c):
        try:
            result = model.comoving_distance(*args)
        except Exception as exc:
            outcomes.append((type(exc), str(exc)))
        else:
            outcomes.append((None, result))
    assert outcomes[0][0] is outcomes[1][0]
    if outcomes[0][0] is None:
        equal_quantity(outcomes[1][1], outcomes[0][1])
    else:
        assert outcomes[0][1] == outcomes[1][1]


def test_known_reference_integration_discrepancy_is_fallback():
    c, r = pair(Om0=0.05, w0=-2)
    z = np.full(32, 16.066512317793066)
    np.testing.assert_array_equal(c.comoving_distance(z).value, r.comoving_distance(z).value)


def test_native_integral_against_tighter_independent_oracle():
    from scipy.integrate import quad

    c, r = pair(Om0=0.6411558203936327, w0=-1.4131309599327628)
    z = np.linspace(0, 4, 33)
    actual = c.comoving_distance(z)
    tighter = (
        np.array(
            [
                quad(lambda x: 1.0 / r.efunc(x), 0, endpoint, epsabs=1e-12, epsrel=1e-12)[0]
                for endpoint in z
            ]
        )
        * r.hubble_distance.value
    )
    assert_allclose(actual.value, tighter, rtol=2e-11, atol=2e-8)
    equal_quantity(actual, r.comoving_distance(z))


def test_high_redshift_reference_discrepancy_is_fallback():
    c, r = pair(Om0=0.6411558203936327, w0=-1.4131309599327628)
    z = np.full(32, 16.760402969859403)
    np.testing.assert_array_equal(c.comoving_distance(z).value, r.comoving_distance(z).value)


def test_redshift_boundary_dispatch():
    from rastropy._config import capture_dispatch

    c, r = pair()
    with capture_dispatch() as audit:
        equal_quantity(c.comoving_distance(np.full(32, 4.0)), r.comoving_distance(np.full(32, 4.0)))
        beyond = np.full(32, np.nextafter(4.0, np.inf))
        np.testing.assert_array_equal(
            c.comoving_distance(beyond).value, r.comoving_distance(beyond).value
        )
    assert sum(count for (_, backend, _), count in audit.items() if backend == "rust") == 1
    assert sum(count for (_, backend, _), count in audit.items() if backend == "astropy") == 1


def test_equality_and_equivalence_with_reference():
    c, r = pair()
    assert c == r
    assert r == c
    assert c.is_equivalent(r)
    assert r.is_equivalent(c)
    assert c != r.clone(w0=-1.2)
    assert not c.is_equivalent(r.clone(w0=-1.2))
    assert c != r.clone(name="another name")
    assert c.is_equivalent(r.clone(name="another name"))
    assert c == r.clone(name=r.name, meta={"observer": "B"})
    assert c.clone(to_nonflat=True) == r.clone(to_nonflat=True)


# Lambda-CDM parity is separate from the constant-w parameter box above.
from rastropy.cosmology import FlatLambdaCDM  # noqa: E402


def lambda_pair(**kwargs):
    params = dict(H0=70, Om0=0.3, Tcmb0=2.725, name="radiation survey", meta={"source": "fixture"})
    params.update(kwargs)
    return FlatLambdaCDM(**params), reference.FlatLambdaCDM(**params)


@pytest.mark.parametrize("neff", [0, 0.1, 0.9, 1, 2.9, 3.04, 6])
@pytest.mark.parametrize("method", ["comoving_distance", "lookback_time"])
def test_lambda_fractional_and_massless_neutrinos(neff, method):
    c, r = lambda_pair(Neff=neff)
    z = np.linspace(0, 4, 64)
    equal_quantity(getattr(c, method)(z), getattr(r, method)(z))


@pytest.mark.parametrize("masses", [[0, 0, 0.06], [0.1, 0.1, 0.1], [0, 0.5, 2]])
@pytest.mark.parametrize("temperature", [1.0, 2.7255, 4.0])
@pytest.mark.parametrize("method", ["comoving_distance", "lookback_time"])
def test_lambda_massive_neutrino_models(masses, temperature, method):
    c, r = lambda_pair(Tcmb0=temperature, m_nu=masses * u.eV)
    z = np.linspace(0, 4, 48)
    equal_quantity(getattr(c, method)(z), getattr(r, method)(z))


@given(
    om=st.floats(0.1, 0.7, allow_nan=False, allow_infinity=False),
    h0=st.floats(50, 100, allow_nan=False, allow_infinity=False),
    temperature=st.floats(1, 4, allow_nan=False, allow_infinity=False),
    mass=st.floats(0, 0.5, allow_nan=False, allow_infinity=False),
    seed=st.integers(0, 2**32 - 1),
)
@settings(max_examples=30, deadline=None)
def test_lambda_random_physical_models(om, h0, temperature, mass, seed):
    c, r = lambda_pair(H0=h0, Om0=om, Tcmb0=temperature, m_nu=[0, 0, mass] * u.eV)
    z = np.random.default_rng(seed).uniform(0, 4, (5, 9))
    equal_quantity(c.comoving_distance(z), r.comoving_distance(z))
    equal_quantity(c.lookback_time(z), r.lookback_time(z))


@pytest.mark.parametrize("shape", [(0,), (), (3,), (8, 9), (2, 4, 5)])
@pytest.mark.parametrize("dtype", [np.int32, np.float32, np.float64])
def test_lambda_shapes_types_and_no_mutation(shape, dtype):
    c, r = lambda_pair(m_nu=[0, 0, 0.06] * u.eV)
    size = int(np.prod(shape)) if shape else 1
    z = np.linspace(0, 4, size).reshape(shape).astype(dtype)
    before = z.copy()
    for method in ["comoving_distance", "lookback_time"]:
        if size == 0:
            for model in [c, r]:
                with pytest.raises(ValueError, match="size 0 inputs"):
                    getattr(model, method)(z)
        else:
            equal_quantity(getattr(c, method)(z), getattr(r, method)(z))
    np.testing.assert_array_equal(z, before)


@pytest.mark.parametrize("realization", reference.available)
def test_lambda_realizations_and_derived_outputs(realization):
    import rastropy.cosmology as fast

    c, r = getattr(fast, realization), getattr(reference, realization)
    assert type(c) is FlatLambdaCDM
    assert c is not r
    assert c == r and r == c
    assert c.is_equivalent(r) and r.is_equivalent(c)
    assert c.meta == r.meta
    z = np.linspace(0.01, 4, 40)
    for method in [
        "comoving_distance",
        "lookback_time",
        "luminosity_distance",
        "angular_diameter_distance",
        "distmod",
        "comoving_volume",
        "differential_comoving_volume",
        "age",
    ]:
        equal_quantity(
            getattr(c, method)(z),
            getattr(r, method)(z),
            rtol=6e-11 if method == "comoving_volume" else RTOL,
        )


@pytest.mark.parametrize(
    "params",
    [
        {"Tcmb0": 0},
        {"Tcmb0": 0.99},
        {"Tcmb0": 4.01},
        {"H0": 49.99},
        {"H0": 100.01},
        {"Om0": 0.09},
        {"Neff": 6.1},
        {"m_nu": [0, 0, 2.01] * u.eV},
    ],
)
def test_lambda_outside_model_domain_exact_reference(params):
    from rastropy._config import capture_dispatch

    c, r = lambda_pair(**params)
    z = np.linspace(0, 4, 64)
    with capture_dispatch() as audit:
        for method in ["comoving_distance", "lookback_time"]:
            np.testing.assert_array_equal(getattr(c, method)(z).value, getattr(r, method)(z).value)
    assert not any(backend == "rust" for (_, backend, _) in audit)


@pytest.mark.parametrize(
    "z",
    [
        np.linspace(-0.5, 4, 33),
        np.full(32, np.nextafter(4.0, np.inf)),
        np.full(32, np.nan),
        np.full(32, np.inf),
        ["bad"] * 32,
        np.arange(32) * u.m,
        np.ma.array(np.linspace(0, 4, 40), mask=False),
    ],
)
def test_lambda_fallback_errors_and_warnings(z):
    c, r = lambda_pair()
    for method in ["comoving_distance", "lookback_time"]:
        outcomes = []
        for model in [r, c]:
            with warnings.catch_warnings(record=True) as captured:
                warnings.simplefilter("always")
                try:
                    result = getattr(model, method)(z)
                    outcome = (None, result)
                except Exception as exc:
                    outcome = (type(exc), str(exc))
            outcomes.append((outcome, [(type(w.message), str(w.message)) for w in captured]))
        (expected, ew), (actual, aw) = outcomes
        assert aw == ew
        assert actual[0] is expected[0]
        if actual[0] is None:
            np.testing.assert_array_equal(actual[1].value, expected[1].value)
            assert actual[1].unit == expected[1].unit
        else:
            assert actual[1] == expected[1]


def test_lambda_broadcast_units_and_noncontiguous():
    c, r = lambda_pair(m_nu=[0, 0, 0.06] * u.eV)
    left = np.linspace(0, 4, 8)[:, None] * cu.redshift
    right = np.linspace(0, 4, 9)[None, :] * cu.redshift
    equal_quantity(c.comoving_distance(left, right), r.comoving_distance(left, right))
    z = np.linspace(0, 4, 128)[::2]
    equal_quantity(c.lookback_time(z * cu.redshift), r.lookback_time(z * cu.redshift))
    equal_quantity(c.comoving_distance(z, z + 1e-12), r.comoving_distance(z, z + 1e-12))


def test_lambda_state_registries_serialization_and_default_cosmology():
    from astropy.cosmology._src.core import _COSMOLOGY_CLASSES

    from rastropy.cosmology import Planck18

    c, r = lambda_pair(m_nu=[0, 0, 0.06] * u.eV)
    assert _COSMOLOGY_CLASSES["FlatLambdaCDM"] is reference.FlatLambdaCDM
    assert repr(c) == repr(r)
    assert str(c) == str(r)
    assert c == r
    assert c != r.clone(H0=71)
    assert c.is_equivalent(r.clone(name="another name"))
    assert c.clone() is c
    assert type(c.clone(H0=71)) is FlatLambdaCDM
    assert c.clone(to_nonflat=True) == r.clone(to_nonflat=True)
    with reference.default_cosmology.set("Planck18"):
        assert reference.default_cosmology.get() is reference.Planck18
        assert reference.default_cosmology.get() is not Planck18
    for restored in [
        pickle.loads(pickle.dumps(c)),
        FlatLambdaCDM.from_format(c.to_format("mapping"), format="mapping"),
        FlatLambdaCDM.from_format(c.to_format("yaml"), format="yaml"),
    ]:
        assert type(restored) is FlatLambdaCDM
        assert restored == c
        equal_quantity(
            restored.comoving_distance(np.linspace(0, 4, 32)),
            r.comoving_distance(np.linspace(0, 4, 32)),
        )


def test_lambda_dispatch_disabled_custom_subclass_and_policies():
    from rastropy._config import capture_dispatch, use_backend

    c, r = lambda_pair()
    z = np.linspace(0, 4, 64)
    with capture_dispatch() as audit:
        for method in ["comoving_distance", "lookback_time"]:
            equal_quantity(getattr(c, method)(z), getattr(r, method)(z))
        with use_backend("astropy"):
            np.testing.assert_array_equal(
                c.comoving_distance(z).value, r.comoving_distance(z).value
            )
        with np.errstate(under="raise"):
            np.testing.assert_array_equal(c.lookback_time(z).value, r.lookback_time(z).value)
    assert sum(n for (_, backend, _), n in audit.items() if backend == "rust") == 2

    class Custom(FlatLambdaCDM):
        pass

    custom = Custom(70, 0.3, Tcmb0=2.725)
    np.testing.assert_array_equal(custom.comoving_distance(z).value, r.comoving_distance(z).value)


def test_lambda_distance_and_time_invariants():
    from rastropy.cosmology import Planck18 as c

    z = np.linspace(0, 4, 64)
    distance = c.comoving_distance(z).value
    lookback = c.lookback_time(z).value
    assert distance[0] == lookback[0] == 0
    assert np.all(np.diff(distance) > 0)
    assert np.all(np.diff(lookback) > 0)
    assert_allclose(c.luminosity_distance(z).value, distance * (1 + z), rtol=2e-11)
    assert_allclose(c.angular_diameter_distance(z).value, distance / (1 + z), rtol=2e-11)
    z = np.linspace(0.001, 3.999, 64)
    step = 1e-5
    derivative = (c.lookback_time(z + step) - c.lookback_time(z - step)) / (2 * step)
    assert_allclose(derivative.value, c.hubble_time.value / ((1 + z) * c.efunc(z)), rtol=1e-8)


def test_lambda_realization_age_dispatch_and_anchor_identity():
    from rastropy._config import capture_dispatch
    from rastropy.cosmology import Planck18

    z = np.linspace(0, 4, 64)
    with capture_dispatch() as audit:
        age = Planck18.age(z)
        lookback = Planck18.lookback_time(z)
        generic, r = lambda_pair(
            H0=62.889814800127986,
            Om0=0.5411986452502612,
            Tcmb0=1.2534381601413012,
            m_nu=[0, 0, 0.24338404341249725] * u.eV,
        )
        np.testing.assert_array_equal(generic.age(z).value, r.age(z).value)
    equal_quantity(age, reference.Planck18.age(z))
    assert_allclose((age + lookback).value, reference.Planck18.age(0).value, rtol=2e-11)
    assert audit[("cosmology.FlatLambdaCDM.age", "rust", "Astropy scalar age(0) anchor")] == 1
    assert audit[("cosmology.FlatLambdaCDM.age", "astropy", "outside validated age domain")] == 1
    modified = Planck18.clone(H0=70)
    with capture_dispatch() as modified_audit:
        equal_quantity(modified.age(z), reference.Planck18.clone(H0=70).age(z))
    assert not any(backend == "rust" for (_, backend, _) in modified_audit)


@pytest.mark.parametrize("model_name", ["FlatwCDM", "FlatLambdaCDM", "Planck18"])
def test_signed_zero_endpoints_match_reference(model_name):
    import rastropy.cosmology as fast

    if model_name == "FlatwCDM":
        c, r = pair()
    elif model_name == "FlatLambdaCDM":
        c, r = lambda_pair()
    else:
        c, r = fast.Planck18, reference.Planck18
    z = np.full(32, -0.0)
    for method in ["comoving_distance", "lookback_time"]:
        actual, expected = getattr(c, method)(z), getattr(r, method)(z)
        equal_quantity(actual, expected)
        np.testing.assert_array_equal(np.signbit(actual.value), np.signbit(expected.value))
