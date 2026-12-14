"""Actual original Column/public/native obligations; source-only until Root QA.

These are numerical tolerance and selected-state tests, not full hidden-state
proofs. Existing ndarray, identity, lifecycle, foreign Context and drift tests
are retained separately from148d without turning old executions into current QA.
"""

import inspect
import warnings

import astropy.cosmology as reference
import astropy.units as u
import numpy as np
import pytest
from astropy.table import Column, MaskedColumn, QTable, Table
from numpy.testing import assert_allclose, assert_array_equal
from rastropy_cosmology_test_runtime import SCOPE_RUNTIME_SUPPORTED, SCOPE_SUCCESS_SKIP_REASON
from rastropy_test_identity import assert_runtime_identity

from rastropy import accelerate_cosmology, capture_dispatch, use_backend

pytestmark = pytest.mark.skipif(not SCOPE_RUNTIME_SUPPORTED, reason=SCOPE_SUCCESS_SKIP_REASON)


def make(kind, n, dtype):
    z = np.linspace(0.02, 0.98, n).astype(dtype)
    if kind == "standalone":
        return None, Column(z, name="Z")
    owner = {"table": Table, "qtable": QTable}[kind]({"Z": z})
    return owner, owner["Z"]


def raw_state(value):
    state = object.__getattribute__(value, "__dict__")
    attrs = {k: v for k, v in state.items() if k not in ("_meta", "indices", "info")}
    info = state.get("info")
    stored = (
        None
        if info is None
        else (
            id(info),
            dict(object.__getattribute__(info, "_attrs")),
            dict(object.__getattribute__(info, "_format_funcs")),
            id(object.__getattribute__(info, "_parent_ref")),
        )
    )
    return (
        tuple(state),
        attrs,
        dict(state["_meta"]),
        tuple(state["indices"]),
        stored,
        value.dtype.str,
        value.shape,
        value.strides,
        tuple(value.flags[k] for k in ("C_CONTIGUOUS", "OWNDATA", "ALIGNED", "WRITEABLE")),
        np.ndarray.view(value, type=np.ndarray).tobytes(),
    )


def observed(function):
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = function()
    return result, [(x.category, str(x.message)) for x in caught]


def equal_public(actual, expected):
    assert type(actual) is type(expected) is u.Quantity
    assert actual.unit == expected.unit == u.Mpc
    assert actual.dtype == expected.dtype == np.dtype("float64")
    assert actual.shape == expected.shape and actual.strides == expected.strides
    assert set(vars(actual)) == set(vars(expected)) == {"_unit"}
    for key in ("C_CONTIGUOUS", "OWNDATA", "ALIGNED", "WRITEABLE"):
        assert actual.flags[key] == expected.flags[key]
    assert_array_equal(np.isfinite(actual.value), np.isfinite(expected.value))
    assert_array_equal(np.signbit(actual.value), np.signbit(expected.value))
    assert_allclose(actual.value, expected.value, rtol=2e-11, atol=2e-8)


@pytest.mark.parametrize("kind", ["standalone", "table", "qtable"])
@pytest.mark.parametrize("dtype", ["=f8", ">f8", "=f4"])
@pytest.mark.parametrize("n", [16, 32, 4096])
def test_original_column_distance_keeps_carrier_info_and_input(kind, dtype, n):
    assert_runtime_identity()
    owner, z = make(kind, n, dtype)
    assert type(z) is Column
    before = raw_state(z)
    expected, ew = observed(lambda: reference.Planck18.comoving_distance(z))
    assert raw_state(z) == before
    # A prebound genuine public method must reach the private owner dynamically.
    public = reference.Planck18.comoving_distance
    with use_backend("auto"), capture_dispatch() as dispatch, accelerate_cosmology() as scope:
        actual, aw = observed(lambda: public(z))
        stats = scope.snapshot()
    equal_public(actual, expected)
    assert ew == aw and raw_state(z) == before
    assert stats["counts"].get("certified_column_distance_calls", 0) == (n >= 32)
    assert stats["counts"].get("successful_native_results", 0) == (n >= 32)
    assert any(backend == "rust" for _, backend, _ in dispatch) == (n >= 32)
    assert scope.restored and not scope.active and owner is not z
    assert_runtime_identity()


@pytest.mark.parametrize("method", ["_integral_age", "_integral_lookback_time"])
def test_column_private_age_lookback_remain_literal_column(method):
    table, z = make("table", 32, "=f8")
    before = raw_state(z)
    expected, ew = observed(lambda: getattr(reference.Planck18, method)(z))
    with accelerate_cosmology() as scope:
        actual, aw = observed(lambda: getattr(reference.Planck18, method)(z))
    assert type(actual) is type(expected) is Column
    assert actual.name == expected.name == "Z"
    assert actual.dtype == expected.dtype and actual.shape == expected.shape
    assert actual.tobytes() == expected.tobytes()
    assert set(vars(actual)) == set(vars(expected))
    assert ew == aw and raw_state(z) == before and table["Z"] is z
    assert scope.counts.get("successful_native_results", 0) == 0 and scope.restored


@pytest.mark.parametrize("kind", ["metadata", "format", "masked", "subclass", "unit"])
def test_unsupported_column_state_is_original_once_and_does_not_touch_callback(kind):
    calls = []

    class Actor:
        def __deepcopy__(self, memo):
            calls.append("deepcopy")
            return self

    class Custom(Column):
        def __array_finalize__(self, obj):
            calls.append("finalize")
            return super().__array_finalize__(obj)

    def create():
        z = Column(np.linspace(0.02, 0.98, 32), name="Z")
        if kind == "metadata":
            vars(z)["_meta"] = {"actor": Actor()}
        elif kind == "format":
            vars(z)["_format"] = lambda value: str(value)
        elif kind == "masked":
            z = MaskedColumn(z, mask=np.zeros(32, dtype=bool))
        elif kind == "subclass":
            z = z.view(Custom)
        elif kind == "unit":
            z.unit = u.dimensionless_unscaled
        return z

    z = create()
    calls.clear()
    expected, ew = observed(lambda: reference.Planck18.comoving_distance(z))
    reference_trace = list(calls)
    calls.clear()
    with accelerate_cosmology() as scope:
        actual, aw = observed(lambda: reference.Planck18.comoving_distance(z))
    assert calls == reference_trace and ew == aw
    assert type(actual) is type(expected)
    assert actual.value.tobytes() == expected.value.tobytes()
    assert scope.counts.get("successful_native_results", 0) == 0 and scope.restored


def test_exact_original_column_descriptor_drift_declines_before_base_view(monkeypatch):
    from rastropy import _cosmology_scope as module

    _, z = make("standalone", 32, "=f8")
    old = Column.__dict__.get("__array_finalize__")
    # A new subclass slot is a class-binding drift, not a forged native success.
    with accelerate_cosmology() as scope:
        monkeypatch.setattr(Column, "parity_probe_marker", object(), raising=False)
        assert module._column_array(z) is False
        expected = reference.Planck18.comoving_distance(z)
        assert scope.counts.get("successful_native_results", 0) == 0
        monkeypatch.delattr(Column, "parity_probe_marker")
    assert expected.unit == u.Mpc and scope.restored
    assert Column.__dict__.get("__array_finalize__") is old


def test_new_private_owner_slots_restore_after_body_error():
    cls = reference.FlatLambdaCDM
    names = ("_integral_comoving_distance_z1z2", "_integral_lookback_time", "_integral_age")
    before = {k: inspect.getattr_static(cls, k) for k in names}
    with pytest.raises(LookupError, match="body"):
        with accelerate_cosmology() as scope:
            reference.Planck18.comoving_distance(Column(np.linspace(0.1, 1, 32), name="Z"))
            raise LookupError("body")
    assert scope.restored and not scope.active
    assert all(
        k not in vars(cls) and inspect.getattr_static(cls, k) is v for k, v in before.items()
    )


def test_readonly_column_accepts_while_indexed_and_strided_columns_fall_back():
    table, plain = make("table", 32, "=f8")
    plain.flags.writeable = False
    expected = reference.Planck18.comoving_distance(plain)
    before = raw_state(plain)
    with accelerate_cosmology() as scope:
        actual = reference.Planck18.comoving_distance(plain)
    equal_public(actual, expected)
    assert raw_state(plain) == before and table["Z"] is plain
    assert scope.counts["successful_native_results"] == 1 and scope.restored
    table, indexed = make("table", 32, "=f8")
    table.add_index("Z")
    for value in (indexed, Column(np.linspace(0.02, 0.98, 64), name="Z")[::2]):
        expected = reference.Planck18.comoving_distance(value)
        with accelerate_cosmology() as scope:
            actual = reference.Planck18.comoving_distance(value)
        assert actual.value.tobytes() == expected.value.tobytes()
        assert scope.counts.get("successful_native_results", 0) == 0 and scope.restored
