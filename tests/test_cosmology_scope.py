"""Original-object scope obligations; normal package imports and real native ABI.

No pass is claimed by this source proposal. Release QA supplies external native
identity pins through the existing portable helper. Private route unit controls
below are explicitly injected control-flow tests, not public/native evidence.
"""

import asyncio
import dataclasses
import inspect
import subprocess
import sys
import warnings
from concurrent.futures import ThreadPoolExecutor
from contextvars import Context, copy_context

import astropy.cosmology as reference
import astropy.units as u
import numpy as np
import pytest
from astropy.cosmology import units as cu
from astropy.cosmology._src.core import _COSMOLOGY_CLASSES
from astropy.cosmology._src.flrw.base import FLRW
from numpy.testing import assert_allclose, assert_array_equal
from rastropy_cosmology_test_runtime import SCOPE_RUNTIME_SUPPORTED, SCOPE_SUCCESS_SKIP_REASON
from rastropy_test_identity import assert_runtime_identity

from rastropy import accelerate_cosmology, capture_dispatch, use_backend

pytestmark = pytest.mark.skipif(not SCOPE_RUNTIME_SUPPORTED, reason=SCOPE_SUCCESS_SKIP_REASON)

# Never turn a supported-runtime import/entry defect into a skip. Unsupported
# collection does not import point-specific implementation/private helpers.
if SCOPE_RUNTIME_SUPPORTED:
    from rastropy import _cosmology_scope as scope_module
else:
    scope_module = None

METHODS = ("comoving_distance", "lookback_time", "age")
NAMES = ("Planck13", "Planck15", "Planck18", "WMAP1", "WMAP3", "WMAP5", "WMAP7", "WMAP9")
CLASS = reference.FlatLambdaCDM
SLOTS = ("_integral_comoving_distance_z1z2", "_integral_lookback_time", "_integral_age")
FLAGS = ("c_contiguous", "f_contiguous", "owndata", "writeable", "aligned")


@pytest.fixture(autouse=True)
def ordinary_runtime(monkeypatch):
    assert_runtime_identity()
    monkeypatch.delenv("RASTROPY_DISABLE_ACCELERATION", raising=False)
    with (
        use_backend("auto"),
        np.errstate(divide="warn", over="warn", under="ignore", invalid="warn"),
    ):
        yield
    assert_runtime_identity()


def binding_state():
    return tuple((name, name in vars(CLASS), inspect.getattr_static(CLASS, name)) for name in SLOTS)


def input_state(value):
    # Quantity forbids .tobytes(). Read bytes from its explicit value extraction;
    # flags below still belong to the original Quantity, not that ndarray view.
    quantity = isinstance(value, u.Quantity)
    storage = value.value if quantity else value
    state = (
        value.dtype.str,
        value.shape,
        value.strides,
        tuple(getattr(value.flags, f) for f in FLAGS),
        storage.tobytes(),
    )
    if quantity:
        state += (
            (
                "quantity",
                type(value),
                str(value.unit),
                type(value.base),
                type(storage),
                bool(np.shares_memory(value, storage)),
            ),
        )
    return state


def freeze(value):
    if isinstance(value, u.Quantity):
        return type(value), str(value.unit), input_state(value.value)
    if type(value) is np.ndarray:
        return type(value), input_state(value)
    if isinstance(value, np.generic):
        return type(value), value.tobytes()
    if dataclasses.is_dataclass(value):
        return type(value), tuple(
            (f.name, freeze(getattr(value, f.name))) for f in dataclasses.fields(value)
        )
    if isinstance(value, tuple) and hasattr(value, "_fields"):
        return type(value), tuple(freeze(v) for v in value)
    if type(value) in (tuple, list):
        return type(value), tuple(freeze(v) for v in value)
    if type(value) is float:
        return float, value.hex()
    if callable(value):
        return "callable", getattr(value, "__func__", value)
    return type(value), value


def model_state(model):
    names = (
        "_nu_info",
        "_inv_efunc_scalar",
        "_inv_efunc_scalar_args",
        "hubble_time",
        "hubble_distance",
        "Ogamma0",
        "Onu0",
        "Tnu0",
        "critical_density0",
    )
    return {name: freeze(vars(model)[name]) for name in names if name in vars(model)}


def observe(model, method, *args, **kwargs):
    before_errors = np.geterr()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            value = getattr(model, method)(*args, **kwargs)
        except Exception as error:
            result = {"error": (type(error), error.args)}
        else:
            result = {"value": value}
    result["warnings"] = [(w.category, str(w.message)) for w in caught]
    assert np.geterr() == before_errors
    return result


def equal_observations(actual, expected, *, exact=False):
    assert actual["warnings"] == expected["warnings"]
    assert actual.get("error") == expected.get("error")
    if "error" in actual:
        return
    left, right = actual["value"], expected["value"]
    assert type(left) is type(right) and left.unit == right.unit
    assert left.dtype == right.dtype and left.shape == right.shape and left.strides == right.strides
    # Actual Quantity storage and its explicit ndarray view are distinct claims.
    for a, b in ((left, right), (left.value, right.value)):
        assert tuple(getattr(a.flags, f) for f in FLAGS) == tuple(
            getattr(b.flags, f) for f in FLAGS
        )
    assert_array_equal(np.isfinite(left.value), np.isfinite(right.value))
    assert_array_equal(np.isnan(left.value), np.isnan(right.value))
    assert_array_equal(np.signbit(left.value), np.signbit(right.value))
    if exact:
        assert left.value.tobytes() == right.value.tobytes()
    else:
        assert_allclose(left.value, right.value, rtol=2e-11, atol=2e-8)


def fresh(name="Planck18"):
    model = getattr(reference, name)
    return CLASS(**dict(model.parameters), name="fresh", meta={"sample": "stable"})


def run_child(code):
    child = subprocess.run([sys.executable, "-I", "-B", "-c", code], capture_output=True, text=True)
    assert child.returncode == 0, child.stdout + child.stderr
    return child


def test_factory_entry_does_not_import_local_classes_or_change_original_registries():
    run_child("""
import inspect, sys
import astropy.cosmology as reference
from astropy.cosmology._src.core import _COSMOLOGY_CLASSES
from astropy.io.misc.yaml import AstropyDumper, AstropyLoader
model = reference.Planck18
slots = ('_integral_age', '_integral_lookback_time', '_integral_comoving_distance_z1z2')
before = {n: inspect.getattr_static(reference.FlatLambdaCDM,n) for n in slots}
registry = dict(_COSMOLOGY_CLASSES)
yaml = dict(AstropyDumper.yaml_representers), dict(AstropyLoader.yaml_constructors)
import rastropy
scope = rastropy.accelerate_cosmology()
assert 'accelerate_cosmology' in rastropy.__all__
assert 'rastropy.cosmology' not in sys.modules
assert all(n not in vars(reference.FlatLambdaCDM) for n in slots)
with scope:
    assert reference.Planck18 is model and type(model) is reference.FlatLambdaCDM
    assert 'rastropy.cosmology' not in sys.modules
assert scope.restored
assert registry == _COSMOLOGY_CLASSES
assert yaml == (dict(AstropyDumper.yaml_representers),dict(AstropyLoader.yaml_constructors))
assert all(n not in vars(reference.FlatLambdaCDM)
           and inspect.getattr_static(reference.FlatLambdaCDM,n) is v
           for n,v in before.items())
""")


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("method", METHODS)
def test_original_eight_public_objects_keep_identity_and_match_reference(name, method):
    model = getattr(reference, name)
    z = np.linspace(0, 4, 32)
    z[:4] = [-0.0, 0.0, np.nextafter(0.0, 1.0), np.nextafter(4.0, 0.0)]
    before, registry, bindings = input_state(z), dict(_COSMOLOGY_CLASSES), binding_state()
    expected = observe(model, method, z)
    with capture_dispatch() as dispatch, accelerate_cosmology() as scope:
        actual = observe(model, method, z)
        assert getattr(reference, name) is model and type(model) is CLASS
    equal_observations(actual, expected)
    assert before == input_state(z) and registry == _COSMOLOGY_CLASSES
    assert bindings == binding_state() and scope.restored
    assert scope.counts["successful_native_results"] == 1
    assert any(backend == "rust" for _, backend, _ in dispatch)


@pytest.mark.parametrize("name", ("Planck18", "WMAP9"))
@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("high", (False, True))
def test_original_large_public_outputs_equal_unchanged_local_engine_bits(name, method, high):
    from rastropy import cosmology as fast

    z = np.linspace(0, 6 if high else 4, 4096)
    before = input_state(z)
    local = observe(getattr(fast, name), method, z)
    expected = observe(getattr(reference, name), method, z)
    with accelerate_cosmology() as scope:
        actual = observe(getattr(reference, name), method, z)
    equal_observations(actual, expected)
    equal_observations(actual, local, exact=True)
    assert scope.counts["successful_native_results"] == 1 and before == input_state(z)
    assert scope.counts["reference_age_anchors"] == int(method == "age")


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize("warm", (False, True))
def test_fresh_and_warm_original_selected_caches_match_reference(method, warm):
    actual, expected = fresh(), fresh()
    if warm:
        for model in (actual, expected):
            model.comoving_distance(0.5)
            model.lookback_time(0.5)
    assert model_state(actual) == model_state(expected)
    z = np.linspace(0.1, 3.0, 32)
    wanted = observe(expected, method, z)
    with accelerate_cosmology():
        got = observe(actual, method, z)
    equal_observations(got, wanted)
    assert model_state(actual) == model_state(expected)


def test_default_deep_alias_and_existing_literal_fast_identity_distinction():
    from rastropy.cosmology.realizations import Planck18 as deep

    from rastropy import cosmology as fast

    model, bindings = reference.Planck18, binding_state()
    assert deep is model and fast.Planck18 is not model
    with reference.default_cosmology.set("Planck18"), accelerate_cosmology() as scope:
        assert reference.default_cosmology.get() is model and model is deep
        assert reference.default_cosmology.get() is not fast.Planck18
        reference.default_cosmology.get().comoving_distance(np.linspace(0, 4, 32))
    assert scope.counts["successful_native_results"] == 1 and bindings == binding_state()


@pytest.mark.parametrize("method", ("luminosity_distance", "distmod", "angular_diameter_distance"))
@pytest.mark.parametrize("quantity", (False, True))
def test_derived_original_methods_keep_upstream_conversion_and_may_admit_public_quantities(
    method, quantity
):
    z = np.linspace(0.1, 3.0, 32)
    value = z * cu.redshift if quantity else z
    before = input_state(value)
    expected = observe(reference.Planck18, method, value)
    with accelerate_cosmology() as scope:
        actual = observe(reference.Planck18, method, value)
    equal_observations(actual, expected)
    assert before == input_state(value)
    assert scope.counts["successful_native_results"] == 1


def test_fresh_public_results_do_not_alias_each_other_inputs_or_private_capsule_storage():
    model, z = reference.Planck18, np.linspace(0.1, 3.0, 32)
    original_private = model._integral_lookback_time(z)
    with accelerate_cosmology() as scope:
        first, second = model.age(z), model.age(z)
        # Private raw-storage parity is explicitly unsupported. Compare only
        # mathematics here; public Quantity/view flags are tested separately.
        private = model._integral_lookback_time(z)
    assert_allclose(private, original_private, rtol=2e-11, atol=2e-8)
    assert not np.shares_memory(first, second) and not np.shares_memory(first, z)
    assert not np.shares_memory(second, private)
    saved = first.value.tobytes()
    second[0] = 0 * u.Gyr
    assert first.value.tobytes() == saved
    assert scope.counts["successful_native_results"] == 3
    assert scope.counts["reference_age_anchors"] == 2


def test_user_clone_and_nonflat_requests_preserve_reference_class_and_registry():
    model, z = reference.Planck18, np.linspace(0.1, 3, 32)
    registry = dict(_COSMOLOGY_CLASSES)
    with accelerate_cosmology() as scope:
        assert model.clone() is model
        named = model.clone(name="scope-user-clone")
        assert type(named) is CLASS
        named.comoving_distance(z)
        nonflat = model.clone(to_nonflat=True)
        assert type(nonflat) is reference.LambdaCDM
        expected = observe(nonflat, "comoving_distance", z)
    equal_observations(observe(nonflat, "comoving_distance", z), expected, exact=True)
    assert scope.counts["successful_native_results"] == 1
    assert registry == _COSMOLOGY_CLASSES


@pytest.mark.parametrize(
    "size,high", [(0, False), (1, False), (31, False), (32, False), (4095, True), (4096, True)]
)
def test_actual_size_and_high_domain_boundary(size, high):
    z = np.full(size, 5.0 if high else 3.0)
    expected = observe(reference.Planck18, "comoving_distance", z)
    with accelerate_cosmology() as scope:
        actual = observe(reference.Planck18, "comoving_distance", z)
    native = size >= (4096 if high else 32)
    equal_observations(actual, expected, exact=not native)
    assert scope.counts["successful_native_results"] == int(native)


@pytest.mark.parametrize("method", METHODS)
@pytest.mark.parametrize(
    "z",
    [
        np.full(32, -1.0),
        np.full(32, np.inf),
        np.full(32, np.nan),
        np.full(32, np.nextafter(6.0, np.inf)),
        np.zeros((8, 8)),
        np.zeros(32, dtype=bool),
        np.zeros(32, dtype=complex),
    ],
)
def test_outside_domain_keeps_exact_outputs_or_specified_failures(method, z):
    before = input_state(z)
    expected = observe(reference.Planck18, method, z)
    with accelerate_cosmology() as scope:
        actual = observe(reference.Planck18, method, z)
    equal_observations(actual, expected, exact=True)
    assert not scope.counts["successful_native_results"] and before == input_state(z)


@pytest.mark.parametrize(
    "value",
    [
        0.5,
        np.float64(0.5),
        np.float32(0.5),
        np.asarray(0.5),
        np.linspace(0, 4, 32) * u.one,
        np.ma.array(np.linspace(0, 4, 32)),
    ],
)
def test_scalar_quantity_and_masked_calls_decline_before_extra_selected_cache_reads(value):
    actual, expected = fresh(), fresh()
    wanted = observe(expected, "lookback_time", value)
    with accelerate_cosmology() as scope:
        got = observe(actual, "lookback_time", value)
    equal_observations(got, wanted, exact=True)
    assert model_state(actual) == model_state(expected)
    assert not scope.counts["successful_native_results"]


def test_foreign_array_protocol_keeps_original_callbacks_failure_and_state():
    class Foreign:
        shape = (32,)

        def __init__(self):
            self.calls = []

        def __array__(self, dtype=None, copy=None):
            self.calls.append((dtype, copy))
            raise TypeError("original foreign conversion")

    actual, expected = fresh(), fresh()
    a, b = Foreign(), Foreign()
    wanted = observe(expected, "comoving_distance", b)
    with accelerate_cosmology() as scope:
        got = observe(actual, "comoving_distance", a)
    equal_observations(got, wanted, exact=True)
    assert a.calls == b.calls and model_state(actual) == model_state(expected)
    assert not scope.counts["successful_native_results"]


@pytest.mark.parametrize("reverse", (False, True))
def test_plain_strided_readonly_pair_intervals_and_whole_high_decline(reverse):
    left = np.linspace(0.1, 3, 64)[::2]
    right = (left + 1e-12).copy()
    left.flags.writeable = right.flags.writeable = False
    if reverse:
        left, right = right, left
    before = input_state(left), input_state(right)
    expected = observe(reference.Planck18, "comoving_distance", left, right)
    with accelerate_cosmology() as scope:
        actual = observe(reference.Planck18, "comoving_distance", left, right)
    equal_observations(actual, expected)
    assert scope.counts["successful_native_results"] == 1
    assert before == (input_state(left), input_state(right))
    left, right = np.full(4096, 1.0), np.full(4096, 5.0)
    expected = observe(reference.Planck18, "comoving_distance", left, right)
    with accelerate_cosmology() as scope:
        actual = observe(reference.Planck18, "comoving_distance", left, right)
    equal_observations(actual, expected, exact=True)
    assert not scope.counts["successful_native_results"]


def test_custom_subclass_and_analytic_radiation_free_instance_keep_reference_routes():
    class CustomScoped148(CLASS):
        @classmethod
        def _register_cls(cls):
            # This test fixture must not add a global unqualified registry key.
            pass

    z = np.linspace(0, 4, 32)
    for model in (CustomScoped148(70, 0.3, Tcmb0=2.725), CLASS(70, 0.3, Tcmb0=0)):
        expected = observe(model, "age", z)
        with accelerate_cosmology() as scope:
            actual = observe(model, "age", z)
        equal_observations(actual, expected, exact=True)
        assert not scope.counts["successful_native_results"]


@pytest.mark.parametrize("method", METHODS)
def test_generic_validated_original_model_keeps_age_reference_and_other_native_routes(method):
    actual = CLASS(70, 0.3, Tcmb0=2.725, m_nu=[0.0, 0.1, 0.2] * u.eV)
    expected = CLASS(70, 0.3, Tcmb0=2.725, m_nu=[0.0, 0.1, 0.2] * u.eV)
    z = np.linspace(0.1, 3.5, 32)
    wanted = observe(expected, method, z)
    with accelerate_cosmology() as scope:
        got = observe(actual, method, z)
    equal_observations(got, wanted, exact=method == "age")
    assert scope.counts["successful_native_results"] == int(method != "age")
    assert model_state(actual) == model_state(expected)


def test_separate_real_native_tail_probe_matches_public_distance_and_keeps_raw_counts_separate():
    from rastropy import _cosmology_integrals as engine
    from rastropy import _native

    model, z = reference.Planck18, np.linspace(0, 6, 4096)
    left = np.zeros_like(z)
    info = model._nu_info
    arguments = [
        left,
        z,
        model.Om0,
        model.Ode0,
        float(model.Ogamma0),
        float(info.neff_per_nu),
        info.n_massless_nu,
        np.require(info.nu_y, dtype=np.float64, requirements=["C", "A"]),
        engine._NODES,
        engine._WEIGHTS,
        False,
        list(engine.realization_key(model)),
        True,
    ]
    integral, counts = _native.flcdm_zero_tail_integrals(*arguments)
    assert counts["rows"] == len(z)
    assert counts["accepted_tail_rows"] == np.count_nonzero(z > 4)
    assert counts["invalid_tail_rows"] == 0
    # This direct, separate untimed probe does not instrument the public call.
    with accelerate_cosmology() as scope:
        public = model.comoving_distance(z)
    assert public.value.tobytes() == (model.hubble_distance * integral).value.tobytes()
    assert scope.counts["successful_native_results"] == 1


def test_structural_native_error_route_contract_propagates_without_fallback_or_anchor():
    # Explicit injected private branch validation, not a claimed Rust failure.
    model, z = reference.Planck18, np.linspace(4.1, 5.0, 32)
    originals = {k: vars(FLRW)[name] for k, name in scope_module._METHODS.items()}
    operations = scope_module._Operations(model, originals)
    calls = []
    operations.eligible = lambda: True
    operations.prepare = lambda *args: ((None, None, (32,)), (1.0,))

    def raised(*args):
        calls.append("tail")
        raise ValueError("native structural error")

    def forbidden(*args):
        pytest.fail("structural native failure incorrectly called reference")

    operations.tail, operations.original = raised, forbidden
    counts = scope_module.Counter()
    with capture_dispatch() as dispatch, pytest.raises(ValueError, match="native structural"):
        scope_module._route("age", (model, z), operations, counts)
    assert calls == ["tail"] and not counts["reference_age_anchors"]
    assert not any(backend == "rust" for _, backend, _ in dispatch)


def test_original_public_argument_errors_and_keyword_warnings_are_preserved():
    model, z = reference.Planck18, np.linspace(0, 4, 32)
    for args, kwargs in [((z, z, z), {}), ((), {}), ((z,), {"unknown": 1}), ((), {"z": z})]:
        expected = observe(model, "comoving_distance", *args, **kwargs)
        with accelerate_cosmology() as scope:
            actual = observe(model, "comoving_distance", *args, **kwargs)
        equal_observations(actual, expected)
        if "z" not in kwargs:
            assert not scope.counts["successful_native_results"]


def test_preexisting_class_integral_patch_is_rejected_without_overwrite(monkeypatch):
    def custom(*args):
        pass

    monkeypatch.setattr(CLASS, SLOTS[0], custom)
    with pytest.raises(RuntimeError, match="own-slot"):
        with accelerate_cosmology():
            pytest.fail("foreign descriptor admitted")
    assert vars(CLASS)[SLOTS[0]] is custom


def test_preexisting_wrong_canonical_base_integral_is_refused_before_install(monkeypatch):
    before = tuple(name in vars(CLASS) for name in SLOTS)
    foreign = FLRW._integral_lookback_time
    monkeypatch.setattr(FLRW, "_integral_age", foreign)
    with pytest.raises(RuntimeError, match="noncanonical original integral"):
        with accelerate_cosmology():
            pytest.fail("wrong canonical original admitted")
    assert FLRW._integral_age is foreign
    assert before == tuple(name in vars(CLASS) for name in SLOTS)


def test_pre_lazy_scope_same_module_wrong_engine_helper_is_refused_without_callbacks():
    run_child("""
import inspect
import astropy.cosmology as reference
from rastropy import accelerate_cosmology
from rastropy import _cosmology_integrals as engine
names = ('_integral_age','_integral_lookback_time','_integral_comoving_distance_z1z2')
before = tuple(inspect.getattr_static(reference.FlatLambdaCDM,n) for n in names)
foreign = engine.tail_integrals
engine.integrals = foreign
try:
    with accelerate_cosmology(): raise AssertionError('wrong helper admitted')
except RuntimeError as error:
    assert 'helper role' in str(error)
else: raise AssertionError('no binding rejection')
assert engine.integrals is foreign
assert all(n not in vars(reference.FlatLambdaCDM) for n in names)
assert before == tuple(inspect.getattr_static(reference.FlatLambdaCDM,n) for n in names)
""")


def test_quadrature_mutation_after_import_is_refused_before_install():
    from rastropy import _cosmology_integrals as engine

    saved, before = engine._NODES.copy(), binding_state()
    try:
        engine._NODES[0] = np.nextafter(engine._NODES[0], np.inf)
        with pytest.raises(RuntimeError, match="quadrature configuration"):
            with accelerate_cosmology():
                pytest.fail("modified quadrature admitted")
        assert before == binding_state()
    finally:
        engine._NODES[:] = saved


@pytest.mark.parametrize("mode", ("backend", "environment", "error_policy"))
def test_dynamic_policy_declines_with_exact_original_results(mode, monkeypatch):
    z = np.linspace(0.1, 3.5, 32)
    expected = observe(reference.Planck18, "comoving_distance", z)
    with accelerate_cosmology() as scope:
        if mode == "backend":
            with use_backend("astropy"):
                actual = observe(reference.Planck18, "comoving_distance", z)
        elif mode == "environment":
            monkeypatch.setenv("RASTROPY_DISABLE_ACCELERATION", "true")
            actual = observe(reference.Planck18, "comoving_distance", z)
        else:
            with np.errstate(under="raise"):
                actual = observe(reference.Planck18, "comoving_distance", z)
    equal_observations(actual, expected, exact=True)
    assert not scope.counts["successful_native_results"]


def test_disabled_entry_is_passive_and_requires_fresh_scope_to_enable():
    before = binding_state()
    with use_backend("astropy"), accelerate_cosmology() as scope:
        assert scope.active and not scope.installed and before == binding_state()
        with use_backend("auto"):
            reference.Planck18.comoving_distance(np.linspace(0, 4, 32))
        assert not scope.counts
    assert scope.restored and before == binding_state()


@pytest.mark.parametrize(
    "mutation",
    (
        "nu_array",
        "nu_list",
        "scalar_args",
        "scalar_function",
        "gamma_cache",
        "coupled_canonical_nu",
    ),
)
def test_mutated_reference_associations_fall_back_to_the_genuine_modified_reference(mutation):
    actual, expected = fresh(), fresh()
    for model in (actual, expected):
        info = model._nu_info
        if mutation in ("nu_array", "coupled_canonical_nu"):
            info.nu_y[0] *= 1.25
        if mutation in ("nu_list", "coupled_canonical_nu"):
            info.nu_y_list[0] *= 1.25
        if mutation == "scalar_args":
            args = model._inv_efunc_scalar_args
            object.__setattr__(model, "_inv_efunc_scalar_args", (args[0] * 0.9, *args[1:]))
        if mutation == "scalar_function":
            object.__setattr__(model, "_inv_efunc_scalar", lambda z, *args: 1.0 / (1.0 + z))
        if mutation == "gamma_cache":
            object.__setattr__(model, "Ogamma0", model.Ogamma0 * 1.1)
    z = np.linspace(0.1, 3.0, 32)
    wanted = observe(expected, "comoving_distance", z)
    with accelerate_cosmology() as scope:
        got = observe(actual, "comoving_distance", z)
    equal_observations(got, wanted, exact=True)
    assert not scope.counts["successful_native_results"]
    # callable identity differs intentionally for two independently made lambdas.
    if mutation != "scalar_function":
        assert model_state(actual) == model_state(expected)


def test_public_and_private_alias_lifetimes_and_body_error_restore_exact_inheritance():
    model, z, before = reference.Planck18, np.linspace(0.1, 3, 32), binding_state()
    public = model.comoving_distance
    private_before = model._integral_lookback_time
    expected = observe(model, "comoving_distance", z)
    original_private = private_before(z)
    with pytest.raises(LookupError, match="body priority"):
        with accelerate_cosmology() as scope:
            equal_observations({"value": public(z), "warnings": []}, expected)
            private_late = model._integral_lookback_time
            assert_array_equal(private_before(z), original_private)
            assert scope.counts["successful_native_results"] == 1
            raise LookupError("body priority")
    assert scope.restored and before == binding_state()
    # After exit the captured private wrapper returns actual original storage.
    late = private_late(z)
    assert input_state(late) == input_state(original_private)
    with pytest.raises(RuntimeError, match="reused"):
        with scope:
            pytest.fail("scope reused")


def test_wrong_context_exit_nested_scope_and_stale_scope_refuse_without_mutation():
    before = binding_state()
    with accelerate_cosmology() as owner:
        active = binding_state()
        with pytest.raises(RuntimeError, match="entering Context"):
            copy_context().run(owner.__exit__, None, None, None)
        assert owner.active and binding_state() == active
        with pytest.raises(RuntimeError, match="nested"):
            with accelerate_cosmology():
                pytest.fail("nested installation")
        assert binding_state() == active
    assert before == binding_state()


def test_unrelated_context_thread_and_inherited_tasks_have_declared_routes():
    model, z = reference.Planck18, np.linspace(0.1, 3, 32)
    expected = observe(model, "comoving_distance", z)
    with accelerate_cosmology() as scope, ThreadPoolExecutor(max_workers=1) as pool:
        a = Context().run(observe, model, "comoving_distance", z)
        b = pool.submit(observe, model, "comoving_distance", z).result()
        equal_observations(a, expected, exact=True)
        equal_observations(b, expected, exact=True)
        assert not scope.counts
        with pytest.raises(RuntimeError, match="main-thread"):
            pool.submit(lambda: accelerate_cosmology().__enter__()).result()

    async def scenario():
        ready = asyncio.Event()

        async def call():
            await ready.wait()
            return observe(model, "comoving_distance", z)

        preexisting = asyncio.create_task(call())
        with accelerate_cosmology() as current:
            inherited = asyncio.create_task(call())
            ready.set()
            earlier, inside = await asyncio.gather(preexisting, inherited)
            equal_observations(earlier, expected, exact=True)
            equal_observations(inside, expected)
            assert current.counts["successful_native_results"] == 1
        assert current.restored

    asyncio.run(scenario())


@pytest.mark.parametrize("after_wrapper", (False, True))
def test_entry_line_event_failure_rolls_back_in_frame_and_next_scope_succeeds(after_wrapper):
    before, scope = binding_state(), accelerate_cosmology()
    prior, fired = sys.gettrace(), []

    class EntryFault(RuntimeError):
        pass

    def trace(frame, event, arg):
        if frame.f_code is scope_module._CosmologyScope.__enter__.__code__ and event == "line":
            owned = sum(name in vars(CLASS) for name in SLOTS)
            if scope.active and scope_module._ACTIVE is scope and bool(owned) == after_wrapper:
                fired.append(owned)
                sys.settrace(None)
                raise EntryFault("in-frame setup")
        return trace

    try:
        sys.settrace(trace)
        with pytest.raises(EntryFault, match="in-frame setup"):
            scope.__enter__()
    finally:
        sys.settrace(prior)
    assert fired and before == binding_state()
    assert not scope.active and not scope.entered and scope.token is None
    assert scope_module._ACTIVE is None and scope_module._CONTEXT.get() is None
    with accelerate_cosmology() as fresh_scope:
        reference.Planck18.comoving_distance(np.linspace(0, 4, 32))
    assert fresh_scope.restored and fresh_scope.counts["successful_native_results"] == 1


def test_all_scope_module_reloads_are_rejected_before_any_namespace_rebinding():
    run_child("""
import importlib, inspect
import astropy.cosmology as ref
from rastropy import accelerate_cosmology
from rastropy import _cosmology_scope as module
names = tuple(module._METHODS.values())
before = tuple(inspect.getattr_static(ref.FlatLambdaCDM,n) for n in names)
with accelerate_cosmology() as active:
    try: importlib.reload(module)
    except RuntimeError as error: assert 'reload' in str(error)
    else: raise AssertionError('active reload accepted')
    assert active.active and module._ACTIVE is active
assert active.restored
unused = accelerate_cosmology()
try: importlib.reload(module)
except RuntimeError as error: assert 'reload' in str(error)
else: raise AssertionError('idle reload accepted')
with unused: pass
assert unused.restored
assert all(n not in vars(ref.FlatLambdaCDM) for n in names)
assert before == tuple(inspect.getattr_static(ref.FlatLambdaCDM,n) for n in names)
""")


def test_foreign_descriptor_and_native_binding_drift_are_not_silently_overwritten(monkeypatch):
    before = binding_state()
    with pytest.raises(RuntimeError, match="native.*drift"):
        with accelerate_cosmology() as scope:
            monkeypatch.setattr(scope.native, "flcdm_integrals", lambda *args: None)
            reference.Planck18.comoving_distance(np.linspace(0, 4, 32))
    assert scope.restored and before == binding_state()
    monkeypatch.undo()

    def foreign(*args):
        return None

    try:
        with pytest.raises(RuntimeError, match="descriptor drift"):
            with accelerate_cosmology() as scope:
                setattr(CLASS, SLOTS[0], foreign)
                reference.Planck18.comoving_distance(np.linspace(0, 4, 32))
        assert vars(CLASS)[SLOTS[0]] is foreign and not scope.restored and scope.issues
    finally:
        delattr(CLASS, SLOTS[0])
    assert before == binding_state()


@pytest.mark.parametrize("kind", ("distance", "lookback", "age"))
def test_injected_tail_none_contract_declines_whole_call_without_age_anchor(kind):
    # Private control-flow test; no claim that a real native call returned None.
    model, z = reference.Planck18, np.linspace(4.1, 5.0, 32)
    originals = {k: vars(FLRW)[name] for k, name in scope_module._METHODS.items()}
    calls = []
    operations = scope_module._Operations(model, originals)
    operations.eligible = lambda: True
    operations.prepare = lambda *args: ((None, None, (32,)), (1.0,))
    operations.tail = lambda *args: calls.append("tail")
    original = operations.original

    def observed(kind, *args):
        calls.append((kind, args))
        return original(kind, *args)

    operations.original = observed
    args = (model, 0.0, z) if kind == "distance" else (model, z)
    expected = original(kind, *args[1:])
    counts = scope_module.Counter()
    with capture_dispatch() as dispatch:
        actual = scope_module._route(kind, args, operations, counts)
    if isinstance(expected, u.Quantity):
        assert actual.unit == expected.unit
        assert actual.value.tobytes() == expected.value.tobytes()
    else:
        assert input_state(actual) == input_state(expected)
    assert calls[0] == "tail" and len(calls) == 2
    assert calls[1][0] == kind and calls[1][1] == args[1:]
    assert counts["native_tail_declines"] == 1 and not counts["reference_age_anchors"]
    assert not any(backend == "rust" for _, backend, _ in dispatch)
