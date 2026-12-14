"""Portable public-scope admission, real native calls and binding regressions."""

import json
import subprocess
import sys

import astropy
import numpy as np
import pytest
from astropy.table import Table
from astropy.table.groups import TableGroups
from test_table_scope_group import input_state, table_state

import rastropy.table as rt
from rastropy import _native, accelerate_tables, capture_dispatch
from rastropy.table import grouped


def test_export_import_and_scope_construction_never_install_patch():
    code = """
from astropy.table import Table
from astropy.table.groups import TableGroups
before = Table.group_by, Table.groups, TableGroups.aggregate
import rastropy
from rastropy import accelerate_tables
scope = accelerate_tables(aggregate=True)
assert 'accelerate_tables' in rastropy.__all__
assert before == (Table.group_by, Table.groups, TableGroups.aggregate)
assert not scope.active and not scope.entered
"""
    result = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("value", [None, 0, 1, "yes", [], np.bool_(True)])
def test_aggregate_option_requires_actual_bool_before_binding_changes(value):
    before = Table.group_by, TableGroups.aggregate
    with pytest.raises(TypeError, match="bool"):
        accelerate_tables(aggregate=value)
    assert before == (Table.group_by, TableGroups.aggregate)


def test_unsupported_version_is_refused_before_binding_changes(monkeypatch):
    before = Table.group_by, TableGroups.aggregate
    monkeypatch.setattr(astropy, "__version__", "7.3.0")
    with pytest.raises(RuntimeError, match="Astropy7.2.4"):
        with accelerate_tables(aggregate=True):
            pytest.fail("unsupported version entered")
    assert before == (Table.group_by, TableGroups.aggregate)


def test_preexisting_original_descriptor_patch_is_not_overwritten(monkeypatch):
    def custom(table, keys):
        return table

    monkeypatch.setattr(Table, "group_by", custom)
    aggregate = TableGroups.aggregate
    with pytest.raises(RuntimeError, match="original class/descriptors"):
        with accelerate_tables():
            pytest.fail("custom descriptor entered")
    assert Table.group_by is custom and TableGroups.aggregate is aggregate


@pytest.mark.parametrize("during", [False, True])
def test_helper_code_drift_is_detected_without_replacing_function(during):
    function = rt._encoded_group_keys
    saved = function.__code__
    original = Table.group_by
    replacement = (lambda *args, **kwargs: None).__code__
    try:
        if during:
            with pytest.raises(RuntimeError, match="code.*drift"):
                with accelerate_tables() as scope:
                    function.__code__ = replacement
                    Table({"id": np.arange(4096)}).group_by("id")
            assert scope.restored and scope.issues
        else:
            function.__code__ = replacement
            with pytest.raises(RuntimeError, match="noncanonical.*code"):
                with accelerate_tables():
                    pytest.fail("custom helper entered")
        assert Table.group_by is original
    finally:
        function.__code__ = saved


def test_preexisting_helper_default_drift_is_detected():
    saved = grouped._plain_metadata.__defaults__
    original = Table.group_by
    try:
        grouped._plain_metadata.__defaults__ = (1,)
        with pytest.raises(RuntimeError, match="defaults"):
            with accelerate_tables(aggregate=True):
                pytest.fail("custom defaults entered")
        assert Table.group_by is original
    finally:
        grouped._plain_metadata.__defaults__ = saved


def test_native_binding_drift_restores_owned_original_methods(monkeypatch):
    original = Table.group_by, TableGroups.aggregate
    with pytest.raises(RuntimeError, match="native.*drift"):
        with accelerate_tables(aggregate=True) as scope:
            monkeypatch.setattr(_native, "table_group_indices_multi", lambda *args: None)
            Table({"id": np.arange(4096)}).group_by("id")
    assert scope.restored and scope.issues
    assert original == (Table.group_by, TableGroups.aggregate)


def test_existing_grouped_objects_and_both_float_kernels_use_actual_native_calls():
    row = np.arange(4096)
    values = (row % 31 - 15) * 0.5 + (row % 7) * 0.125
    reference = Table({"id": row % 128, "band": row % 2, "f64": values, "f32": values.astype("f4")})
    actual = reference.copy()
    expected_groups = reference.group_by(["id", "band"])
    expected = expected_groups.groups.aggregate(np.median)
    original = Table.group_by, TableGroups.aggregate
    targets = {
        _native.table_group_indices_multi: "group_multi",
        _native.segmented_reduce: "reduce_f64",
        _native.segmented_reduce_f32: "reduce_f32",
    }
    counts = {name: 0 for name in targets.values()}

    def profile(frame, event, arg):
        if event == "c_call" and arg in targets:
            counts[targets[arg]] += 1

    prior = sys.getprofile()
    try:
        with capture_dispatch() as dispatch, accelerate_tables(aggregate=True) as scope:
            sys.setprofile(profile)
            result = actual.group_by(["id", "band"]).groups.aggregate(np.median)
            sys.setprofile(prior)
        assert scope.restored
    finally:
        sys.setprofile(prior)
    assert table_state(result) == table_state(expected)
    assert input_state(actual) == input_state(reference)
    assert original == (Table.group_by, TableGroups.aggregate)
    assert counts["group_multi"] == counts["reduce_f64"] == 1
    f32_supported = np.__version__ == "2.5.5" and np.getbufsize() == 8192
    assert counts["reduce_f32"] == int(f32_supported)
    assert any(backend == "rust" for _, backend, _ in dispatch)


def test_scope_configuration_is_readonly_and_reuse_is_rejected():
    scope = accelerate_tables(aggregate=True)
    with scope:
        with pytest.raises(AttributeError):
            scope.aggregate_enabled = False
    assert scope.restored
    with pytest.raises(RuntimeError, match="reused"):
        with scope:
            pytest.fail("scope reused")


@pytest.mark.parametrize(
    "name,value",
    [
        ("_MIN_GROUPS", 0),
        ("_MAX_GROUP_ROWS", 8192),
        ("_F32_REFERENCE_NUMPY", "future"),
        ("_F32_REFERENCE_BUFFER", 4096),
        (
            "_DEFAULT_ERRORS",
            {"divide": "raise", "over": "raise", "under": "raise", "invalid": "raise"},
        ),
    ],
)
def test_preexisting_guard_literal_drift_is_not_admitted(monkeypatch, name, value):
    original = Table.group_by, TableGroups.aggregate
    monkeypatch.setattr(grouped, name, value)
    with pytest.raises(RuntimeError, match="guard literal drift"):
        with accelerate_tables(aggregate=True):
            pytest.fail("modified numeric domain admitted")
    assert original == (Table.group_by, TableGroups.aggregate)


def test_preexisting_native_module_alias_drift_is_not_admitted(monkeypatch):
    original = Table.group_by, TableGroups.aggregate
    monkeypatch.setattr(grouped, "_native", object())
    with pytest.raises(RuntimeError, match="native helper drift"):
        with accelerate_tables(aggregate=True):
            pytest.fail("foreign native alias admitted")
    assert original == (Table.group_by, TableGroups.aggregate)


def test_preexisting_function_guard_drift_is_not_admitted(monkeypatch):
    original = Table.group_by, TableGroups.aggregate
    functions = ((np.mean, "median"), *grouped._FUNCTIONS[1:])
    monkeypatch.setattr(grouped, "_FUNCTIONS", functions)
    with pytest.raises(RuntimeError, match="function guard drift"):
        with accelerate_tables(aggregate=True):
            pytest.fail("foreign reducer identity admitted")
    assert original == (Table.group_by, TableGroups.aggregate)


def test_preimport_canonical_wrong_original_method_is_refused_without_overwriting_it():
    code = """
import json, sys
from astropy.table import Table
from astropy.table.groups import TableGroups
Table.group_by = Table.copy
before = Table.group_by, TableGroups.aggregate
from rastropy import accelerate_tables
assert 'rastropy.table' not in sys.modules
try:
    with accelerate_tables():
        raise AssertionError('wrong canonical method admitted')
except RuntimeError as error:
    assert 'original class/descriptors' in str(error)
else:
    raise AssertionError('missing admission failure')
assert before == (Table.group_by, TableGroups.aggregate)
print(json.dumps({'rejected': True, 'bindings_unchanged': True}))
"""
    result = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {"rejected": True, "bindings_unchanged": True}


@pytest.mark.parametrize("replacement", ["other_canonical", "callable_object"])
def test_preexisting_helper_wrong_binding_is_refused_before_callbacks(monkeypatch, replacement):
    seen = []

    class Probe:
        def __call__(self, *args, **kwargs):
            seen.append("called")
            raise AssertionError("custom helper invoked")

    value = rt._group_by_native if replacement == "other_canonical" else Probe()
    monkeypatch.setattr(rt, "_group_by", value)
    original = Table.group_by, TableGroups.aggregate
    with pytest.raises(RuntimeError, match="helper binding"):
        with accelerate_tables():
            pytest.fail("wrong helper admitted")
    assert not seen and original == (Table.group_by, TableGroups.aggregate)
