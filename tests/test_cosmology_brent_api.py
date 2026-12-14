"""Full public-call observations for the candidate reference-shaped inverse API."""

import warnings

import astropy.cosmology as reference
import astropy.units as u
import numpy as np
import pytest

import rastropy.cosmology as fast
from rastropy import capture_dispatch, use_backend
from rastropy.cosmology._brent_reference import reference_ready
from rastropy.cosmology._inverse_brent import z_at_value

METHODS = (
    "comoving_distance",
    "luminosity_distance",
    "age",
    "lookback_time",
    "distmod",
    "comoving_volume",
)
NAMES = ("Planck13", "Planck15", "Planck18", "WMAP1", "WMAP3", "WMAP5", "WMAP7", "WMAP9")


def assert_output(actual, expected, target):
    assert type(actual) is type(expected) is u.Quantity
    assert actual.unit is expected.unit
    assert actual.dtype == expected.dtype
    assert actual.dtype.metadata == expected.dtype.metadata
    assert actual.shape == expected.shape and actual.strides == expected.strides
    for name in ("C_CONTIGUOUS", "F_CONTIGUOUS", "OWNDATA", "WRITEABLE", "ALIGNED"):
        assert actual.flags[name] == expected.flags[name]
    assert not np.shares_memory(actual, target)
    # Same Brent algorithm, independently evaluated forward integrals.
    np.testing.assert_allclose(actual.value, expected.value, rtol=2e-8, atol=2e-10)


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("method", METHODS)
def test_canonical_methods_original_defaults_and_high_roots(name, method):
    assert reference_ready()
    roots = np.geomspace(0.0101, 5.98, 32)
    np.random.default_rng(195).shuffle(roots)
    target = getattr(getattr(reference, name), method)(roots)
    before = target.value.tobytes()
    with capture_dispatch() as audit:
        actual = z_at_value(getattr(getattr(fast, name), method), target)
    expected = reference.z_at_value(getattr(getattr(reference, name), method), target)
    assert_output(actual, expected, target)
    assert target.value.tobytes() == before
    assert audit[("cosmology.z_at_value", "rust", "batched reference Brent algorithm")] == 1


@pytest.mark.parametrize("method", ["luminosity_distance", "age"])
def test_native_4096_branch_all_rows_and_storage_match_scalar_reference(method):
    roots = np.geomspace(0.0101, 5.98, 32)
    source = getattr(reference.Planck18, method)(roots)
    # Repeated lanes exercise the native fit threshold and divergent stop times;
    # this is a correctness fixture, not a replicated benchmark input.
    target = np.tile(source.value, 128) * source.unit
    target.flags.writeable = False
    with capture_dispatch() as audit:
        actual = z_at_value(getattr(fast.Planck18, method), target)
    scalar = reference.z_at_value(getattr(reference.Planck18, method), source)
    expected = np.tile(scalar.value, 128) * scalar.unit
    assert_output(actual, expected, target)
    assert not target.flags.writeable
    assert audit[("cosmology.z_at_value", "rust", "batched reference Brent algorithm")] == 1


def observe(function, func, target, **options):
    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always")
        try:
            result = function(func, target, **options)
        except Exception as error:
            result = (type(error), str(error))
    return result, [(type(w.message), str(w.message)) for w in captured]


@pytest.mark.parametrize(
    "case",
    [
        "scalar",
        "short",
        "empty",
        "shape",
        "float32",
        "metadata",
        "wrong_unit",
        "nan",
        "unbracketed",
        "zero_bound",
        "tiny_unit",
        "overflow_unit",
        "bounded",
        "maxfun",
        "bracket",
        "reference_model",
        "noncanonical",
        "array_bound",
        "wide_bound",
    ],
)
def test_declined_inputs_match_exact_reference_result_warning_or_failure(case):
    func = fast.Planck18.comoving_distance
    target = reference.Planck18.comoving_distance(np.linspace(0.1, 3.8, 32))
    options = {}
    if case == "scalar":
        target = target[0]
    elif case == "short":
        target = target[:3]
    elif case == "empty":
        target = target[:0]
    elif case == "shape":
        target = target.reshape(4, 8)
    elif case == "float32":
        target = target.astype(np.float32)
    elif case == "metadata":
        raw = np.empty(target.shape, dtype=np.dtype("f8", metadata={"origin": "test"}))
        raw[:] = target.value
        target = raw.view(u.Quantity)
        target._set_unit(u.Mpc)
        assert target.dtype.metadata == {"origin": "test"}
    elif case == "wrong_unit":
        target = target.value * u.s
    elif case == "nan":
        target[0] = np.nan * target.unit
    elif case == "unbracketed":
        target = np.full(32, -1.0) * u.Mpc
    elif case == "zero_bound":
        func = fast.Planck18.distmod
        target = reference.Planck18.distmod(np.linspace(0.1, 3.8, 32))
        options["zmin"] = 0
    elif case == "tiny_unit":
        func = fast.Planck18.age
        target = np.full(32, 1e308) * u.Unit(2e-308 * u.Gyr)
    elif case == "overflow_unit":
        target = np.full(32, 1e308) * u.Gpc
    elif case == "bounded":
        options["method"] = "bounded"
    elif case == "maxfun":
        options["maxfun"] = 3
    elif case == "bracket":
        options["bracket"] = (0.1, 3.8)
    elif case == "reference_model":
        func = reference.Planck18.comoving_distance
    elif case == "noncanonical":
        func = fast.FlatLambdaCDM(70, 0.3, Tcmb0=3).comoving_distance
    elif case == "array_bound":
        options["zmax"] = np.full(32, 1000.0)
    elif case == "wide_bound":
        options["zmax"] = 1001
    expected, expected_warnings = observe(reference.z_at_value, func, target, **options)
    with capture_dispatch() as audit:
        actual, actual_warnings = observe(z_at_value, func, target, **options)
    assert actual_warnings == expected_warnings
    if isinstance(expected, tuple):
        assert actual == expected
    else:
        assert_output(actual, expected, target)
        if case != "reference_model":
            assert actual.value.tobytes() == expected.value.tobytes()
    if case == "reference_model":
        # Original canonical objects now share the admitted numerical domain.
        assert audit[("cosmology.z_at_value", "rust", "batched reference Brent algorithm")] == 1
    else:
        assert audit[("cosmology.z_at_value", "astropy", "outside batched Brent domain")] == 1


@pytest.mark.parametrize("control", ["backend", "numpy", "solver_binding"])
def test_context_or_changed_solver_uses_reference_and_restores_state(control, monkeypatch):
    import scipy.optimize

    target = reference.Planck18.comoving_distance(np.linspace(0.1, 3.8, 32))
    function = fast.Planck18.comoving_distance
    calls = []
    if control == "solver_binding":
        original = scipy.optimize.minimize_scalar

        def changed(*args, **kwargs):
            calls.append(1)
            return original(*args, **kwargs)

        monkeypatch.setattr(scipy.optimize, "minimize_scalar", changed)
    context = (
        use_backend("astropy")
        if control == "backend"
        else np.errstate(over="raise" if control == "numpy" else "warn")
    )
    initial = np.geterr()
    with context:
        expected = reference.z_at_value(function, target)
        before = len(calls)
        with capture_dispatch() as audit:
            actual = z_at_value(function, target)
        assert np.array_equal(actual, expected)
        assert audit[("cosmology.z_at_value", "astropy", "outside batched Brent domain")] == 1
        if control == "solver_binding":
            assert len(calls) - before == 32
    assert np.geterr() == initial


def test_bounded_solver_chunks_preserve_all_targets_and_output_storage(monkeypatch):
    from rastropy.cosmology import _inverse_brent as implementation

    sizes = []
    original = implementation._minimize_scalar_brent_batch

    def observed(evaluate, size, **options):
        sizes.append(size)
        return original(evaluate, size, **options)

    monkeypatch.setattr(implementation, "_CHUNK_ROWS", 32)
    monkeypatch.setattr(implementation, "_minimize_scalar_brent_batch", observed)
    roots = np.linspace(0.02, 5.8, 70)
    target = reference.Planck18.luminosity_distance(roots)
    before = target.value.tobytes()
    actual = z_at_value(fast.Planck18.luminosity_distance, target)
    expected = reference.z_at_value(reference.Planck18.luminosity_distance, target)
    assert sizes == [32, 38]
    assert_output(actual, expected, target)
    assert target.value.tobytes() == before
