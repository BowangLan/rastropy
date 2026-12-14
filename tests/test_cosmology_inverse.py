"""Root accuracy is distinct from the reference minimizer's last digits."""

import warnings

import astropy.cosmology as reference
import numpy as np
import pytest
from astropy import units as u
from astropy.cosmology import units as cu
from scipy.optimize import brentq

import rastropy.cosmology as fast
from rastropy._config import capture_dispatch, use_backend


def model_pair(kind):
    if kind == "planck":
        return fast.Planck18, reference.Planck18
    if kind == "w":
        params = dict(H0=70, Om0=0.3, w0=-0.8)
        return fast.FlatwCDM(**params), reference.FlatwCDM(**params)
    params = dict(H0=62, Om0=0.54, Tcmb0=3.5, m_nu=[0, 0.5, 1.5] * u.eV)
    return fast.FlatLambdaCDM(**params), reference.FlatLambdaCDM(**params)


@pytest.mark.parametrize("kind", ["planck", "w", "massive"])
@pytest.mark.parametrize(
    "name", ["comoving_distance", "luminosity_distance", "distmod", "comoving_volume"]
)
def test_batch_inverse_against_tight_scalar_root_and_reference_minimizer(kind, name):
    candidate, original = model_pair(kind)
    # Recover shuffled roots, including the admitted redshift domain edges.
    z = np.geomspace(0.01001, 3.989, 32)
    np.random.default_rng(191).shuffle(z)
    target = getattr(original, name)(z)
    before = target.copy()
    with capture_dispatch() as audit:
        actual = fast.z_at_value_batch(getattr(candidate, name), target)
    assert actual.unit == cu.redshift
    assert audit[("cosmology.z_at_value_batch", "rust", "batched bisection")] == 1
    assert any(
        backend == "rust" and operation.endswith("comoving_distance")
        for operation, backend, _ in audit
    )
    np.testing.assert_array_equal(target, before)

    tight = np.array(
        [
            brentq(
                lambda x: getattr(original, name)(x).value - value, 1e-8, 4, xtol=5e-15, rtol=1e-14
            )
            for value in target.value
        ]
    )
    assert np.all(np.abs(actual.value - tight) <= 1e-8 * np.abs(tight) + 2e-10)
    # This independently constructed target has known roots as well.
    assert np.all(np.abs(actual.value - z) <= 1e-8 * z + 2e-10)
    expected = reference.z_at_value(getattr(original, name), target, zmax=4)
    assert np.all(np.abs(actual.value - expected.value) <= 2e-8 * z + 2e-10)


@pytest.mark.parametrize(
    "kind,name", [("planck", "age"), ("planck", "lookback_time"), ("massive", "lookback_time")]
)
@pytest.mark.parametrize("ztol", [1e-8, 1e-6, 1e-4])
def test_increasing_and_decreasing_time_roots(kind, name, ztol):
    candidate, original = model_pair(kind)
    z = np.linspace(0.0101, 3.98, 32)
    # Different compatible units must yield the same target and output shape.
    target = getattr(original, name)(z).to(u.yr)
    with capture_dispatch() as audit:
        actual = fast.z_at_value_batch(getattr(candidate, name), target, ztol=ztol)
    assert audit[("cosmology.z_at_value_batch", "rust", "batched bisection")] == 1
    assert np.all(np.abs(actual.value - z) <= ztol * z + 2e-10)


def outcome(function, *args, **kwargs):
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always")
        try:
            result = function(*args, **kwargs)
        except Exception as exc:
            result = (type(exc), str(exc))
    return result, [(type(item.message), str(item.message)) for item in captured]


@pytest.mark.parametrize(
    "case",
    [
        "scalar",
        "short",
        "shape",
        "float32",
        "nonquantity",
        "wrong_unit",
        "outside",
        "small_root",
        "large_root",
        "near_bound",
        "unbracketed",
        "nan",
        "angular",
        "reference_model",
        "general_age",
        "golden",
        "bounded",
        "maxfun",
        "bracket",
        "array_bound",
        "strict_ztol",
        "wide_bound",
    ],
)
def test_fallback_is_exact_reference_result_warning_or_error(case):
    candidate, original = model_pair("planck")
    func = candidate.comoving_distance
    target = original.comoving_distance(np.linspace(0.1, 3.8, 32))
    kwargs = {"zmax": 4}
    if case == "scalar":
        target = target[0]
    elif case == "short":
        target = target[:3]
    elif case == "shape":
        target = target.reshape(4, 8)
    elif case == "float32":
        target = target.astype(np.float32)
    elif case == "nonquantity":
        target = target.value
    elif case == "wrong_unit":
        target = target.value * u.s
    elif case == "outside":
        func = fast.FlatwCDM(70, 0.01, w0=-0.8).comoving_distance
    elif case in {"small_root", "large_root", "near_bound"}:
        root = {"small_root": 0.001, "large_root": 3.995, "near_bound": 3.99999}[case]
        target = original.comoving_distance(np.full(32, root))
    elif case == "unbracketed":
        target = original.comoving_distance(np.full(32, 4.5))
    elif case == "nan":
        target[0] = np.nan * target.unit
    elif case == "angular":
        func = candidate.angular_diameter_distance
        target = original.angular_diameter_distance(np.linspace(0.1, 1, 32))
        kwargs["zmax"] = 1.5
    elif case == "reference_model":
        func = original.comoving_distance
    elif case == "general_age":
        candidate, original = model_pair("massive")
        func = candidate.age
        target = original.age(np.linspace(0.1, 3.8, 32))
    elif case in {"golden", "bounded"}:
        kwargs["method"] = case.title()
    elif case == "maxfun":
        kwargs["maxfun"] = 2
    elif case == "bracket":
        kwargs["bracket"] = (0.01, 1)
    elif case == "array_bound":
        kwargs["zmax"] = np.full(32, 4)
    elif case == "strict_ztol":
        kwargs["ztol"] = 1e-12
    elif case == "wide_bound":
        kwargs["zmax"] = 10
    expected, expected_warnings = outcome(reference.z_at_value, func, target, **kwargs)
    with capture_dispatch() as audit:
        actual, actual_warnings = outcome(fast.z_at_value_batch, func, target, **kwargs)
    assert actual_warnings == expected_warnings
    if isinstance(expected, tuple):
        assert actual == expected
    else:
        np.testing.assert_array_equal(actual, expected)
    assert not any(
        operation == "cosmology.z_at_value_batch" and backend == "rust"
        for operation, backend, _ in audit
    )


def test_reference_entry_point_default_bound_and_backend_controls():
    assert fast.z_at_value.__wrapped__ is reference.z_at_value
    target = reference.Planck18.comoving_distance(np.linspace(0.1, 3.8, 32))
    with use_backend("astropy"):
        original = fast.z_at_value(fast.Planck18.comoving_distance, target)
    np.testing.assert_array_equal(
        original, reference.z_at_value(fast.Planck18.comoving_distance, target)
    )
    expected = reference.z_at_value(fast.Planck18.comoving_distance, target, zmax=4)
    with capture_dispatch() as audit, use_backend("astropy"):
        actual = fast.z_at_value_batch(fast.Planck18.comoving_distance, target)
    np.testing.assert_array_equal(actual, expected)
    assert not any(backend == "rust" for _, backend, _ in audit)
    with np.errstate(under="raise"), capture_dispatch() as audit:
        actual = fast.z_at_value_batch(fast.Planck18.comoving_distance, target)
    np.testing.assert_array_equal(actual, expected)
    assert not any(backend == "rust" for _, backend, _ in audit)


def test_noncontiguous_targets_bounded_interval_and_no_cache(monkeypatch):
    target = reference.Planck18.comoving_distance(np.linspace(0.1, 3.8, 64))[::2]
    assert not target.value.flags.c_contiguous
    first = fast.z_at_value_batch(fast.Planck18.comoving_distance, target, zmin=0.05, zmax=3.9)

    # Every invocation must make forward evaluations. A persistent target/result
    # cache would incorrectly make this second invocation succeed.
    def fail(*args, **kwargs):
        raise RuntimeError("fresh forward evaluation")

    monkeypatch.setattr(fast.FlatLambdaCDM, "_native_integrals", fail)
    with pytest.raises(RuntimeError, match="fresh forward evaluation"):
        fast.z_at_value_batch(fast.Planck18.comoving_distance, target, zmin=0.05, zmax=3.9)
    assert np.all((first.value > 0.05) & (first.value < 3.9))


@pytest.mark.parametrize("name", ["comoving_distance", "distmod", "lookback_time"])
def test_random_models_and_parameter_domain_corners(name):
    rng = np.random.default_rng(191)
    # Include the broad native-forward parameter limits, then independently
    # sample interior models. Targets come from scalar reference quadrature.
    params = [
        dict(H0=50, Om0=0.1, Tcmb0=1, Neff=0),
        dict(H0=100, Om0=0.9, Tcmb0=4, Neff=6, m_nu=np.zeros(6) * u.eV),
        dict(H0=50, Om0=0.1, Tcmb0=4, Neff=6, m_nu=[0, 0, 0, 0, 2, 2] * u.eV),
        dict(H0=100, Om0=0.9, Tcmb0=1, Neff=3.04, m_nu=[2, 2, 2] * u.eV),
    ]
    params += [
        dict(
            H0=rng.uniform(50, 100),
            Om0=rng.uniform(0.1, 0.8),
            Tcmb0=rng.uniform(1, 4),
            Neff=rng.uniform(0, 6),
            m_nu=rng.uniform(0, 2) * u.eV,
        )
        for _ in range(4)
    ]
    for values in params:
        candidate = fast.FlatLambdaCDM(**values)
        original = reference.FlatLambdaCDM(**values)
        z = rng.uniform(0.01001, 3.989, 32)
        target = getattr(original, name)(z)
        with capture_dispatch() as audit:
            actual = fast.z_at_value_batch(getattr(candidate, name), target)
        assert audit[("cosmology.z_at_value_batch", "rust", "batched bisection")] == 1
        assert np.all(np.abs(actual.value - z) <= 1e-8 * z + 2e-10)


@pytest.mark.parametrize(
    "om,w0,h0", [(0.1, -1.5, 50), (1, -0.3, 100), (0.1, -0.3, 100), (1, -1.5, 50)]
)
def test_constant_w_parameter_domain_corners(om, w0, h0):
    candidate = fast.FlatwCDM(h0, om, w0=w0)
    original = reference.FlatwCDM(h0, om, w0=w0)
    z = np.geomspace(0.01001, 3.989, 32)
    target = original.luminosity_distance(z)
    with capture_dispatch() as audit:
        actual = fast.z_at_value_batch(candidate.luminosity_distance, target)
    assert audit[("cosmology.z_at_value_batch", "rust", "batched bisection")] == 1
    assert np.all(np.abs(actual.value - z) <= 1e-8 * z + 2e-10)


def test_readonly_scaled_unit_strided_targets_storage_and_no_mutation():
    z = np.geomspace(0.01001, 3.989, 64)[::-2]
    target = reference.Planck18.comoving_distance(z).to(u.kpc)[::-1]
    before = target.copy()
    target.flags.writeable = False
    actual = fast.z_at_value_batch(fast.Planck18.comoving_distance, target)
    expected = reference.z_at_value(fast.Planck18.comoving_distance, target, zmax=4)
    np.testing.assert_array_equal(target, before)
    assert not target.flags.writeable
    assert type(actual) is type(expected)
    assert actual.dtype == expected.dtype
    assert actual.strides == expected.strides
    for flag in ["C_CONTIGUOUS", "F_CONTIGUOUS", "OWNDATA", "WRITEABLE", "ALIGNED"]:
        assert actual.flags[flag] == expected.flags[flag]
    assert np.all(np.abs(actual.value - z[::-1]) <= 1e-8 * z[::-1] + 2e-10)


@pytest.mark.parametrize("kind", ["callback", "subclass", "patched_method", "disabled"])
def test_custom_callables_classes_methods_and_environment_keep_reference_path(kind, monkeypatch):
    model = fast.Planck18
    if kind == "subclass":

        class Custom(fast.FlatLambdaCDM):
            pass

        model = Custom(**dict(model.parameters))
    if kind == "patched_method":
        standard = fast.FlatLambdaCDM.comoving_distance

        def changed(self, z):
            return standard(self, z)

        monkeypatch.setattr(fast.FlatLambdaCDM, "comoving_distance", changed)
    if kind == "disabled":
        monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "true")
    func = model.comoving_distance
    if kind == "callback":

        def func(z):
            return model.comoving_distance(z)

    target = reference.Planck18.comoving_distance(np.linspace(0.1, 3.8, 32))
    expected = reference.z_at_value(func, target, zmax=4)
    with capture_dispatch() as audit:
        actual = fast.z_at_value_batch(func, target)
    np.testing.assert_array_equal(actual, expected)
    assert not any(
        operation == "cosmology.z_at_value_batch" and backend == "rust"
        for operation, backend, _ in audit
    )


def test_verbose_retains_reference_solver_output(capsys):
    target = reference.Planck18.comoving_distance(np.linspace(0.1, 3.8, 32))
    expected = reference.z_at_value(fast.Planck18.comoving_distance, target, zmax=4, verbose=True)
    expected_output = capsys.readouterr().out
    actual = fast.z_at_value_batch(fast.Planck18.comoving_distance, target, verbose=True)
    actual_output = capsys.readouterr().out
    np.testing.assert_array_equal(actual, expected)
    assert actual_output == expected_output
    assert "success" in actual_output


@pytest.mark.parametrize("warning_action", ["always", "error"])
def test_overflowing_unit_conversion_preserves_reference_warning_and_error(warning_action):
    target = np.full(32, 1e308) * u.Gpc

    def observed(function):
        with warnings.catch_warnings(record=True) as captured:
            warnings.simplefilter(warning_action)
            try:
                result = function(fast.Planck18.comoving_distance, target, zmax=4)
            except Exception as error:
                result = (type(error), str(error))
        return result, [(type(item.message), str(item.message)) for item in captured]

    original_policy = np.geterr()
    expected = observed(reference.z_at_value)
    actual = observed(fast.z_at_value_batch)
    assert actual == expected
    assert np.geterr() == original_policy


@pytest.mark.parametrize("warning_action", ["always", "error"])
@pytest.mark.parametrize("case", ["tiny_age_unit", "zero_distmod_bound"])
def test_reference_endpoint_warnings_are_not_skipped(case, warning_action):
    if case == "tiny_age_unit":
        func = fast.Planck18.age
        target = np.full(32, 1e308) * u.Unit(2e-308 * u.Gyr)
        options = {"zmax": 4}
    else:
        func = fast.Planck18.distmod
        target = func(np.linspace(0.1, 3.8, 32))
        options = {"zmin": 0, "zmax": 4}

    def observed(function):
        with warnings.catch_warnings(record=True) as captured:
            warnings.simplefilter(warning_action)
            try:
                result = function(func, target, **options)
            except Exception as error:
                result = (type(error), str(error))
        return result, [(type(item.message), str(item.message)) for item in captured]

    expected, expected_warnings = observed(reference.z_at_value)
    actual, actual_warnings = observed(fast.z_at_value_batch)
    assert actual_warnings == expected_warnings
    if isinstance(expected, tuple):
        assert actual == expected
    else:
        assert type(actual) is type(expected) and actual.unit == expected.unit
        np.testing.assert_array_equal(actual, expected)


def test_global_unit_equivalency_callbacks_keep_reference_order_and_values():
    target = reference.Planck18.age(np.linspace(0.1, 3.8, 32)).value * u.m

    def observed(function):
        calls = []

        def convert(tag, value):
            array = np.asarray(value)
            calls.append((tag, array.shape, array.dtype.str, array.tobytes()))
            return value

        equivalencies = [
            (u.m, u.Gyr, lambda x: convert("forward", x), lambda x: convert("backward", x))
        ]
        with u.set_enabled_equivalencies(equivalencies):
            result = function(fast.Planck18.age, target, zmax=4)
        return result, calls

    expected, expected_calls = observed(reference.z_at_value)
    actual, actual_calls = observed(fast.z_at_value_batch)
    assert expected_calls and actual_calls == expected_calls
    np.testing.assert_array_equal(actual, expected)
