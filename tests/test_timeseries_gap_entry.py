"""Prepared focused tests. Root runs them only after the201 native build."""

import warnings
from collections import Counter

import pytest

from rastropy import _timeseries_gap_entry as prototype


@pytest.fixture
def entry():
    from rastropy import _native

    if not hasattr(_native, "downsample_gap_keep"):
        pytest.skip("201 native export unavailable; no accelerated pass is asserted")
    return prototype.GapEntry(_native)


def table_fixture(rows=128):
    import numpy as np
    from astropy import units as u
    from astropy.time import Time
    from astropy.timeseries import TimeSeries

    x = np.arange(rows, dtype=np.float64)
    table = TimeSeries(time=Time(2451545.0, x / 86400, format="jd", scale="tdb"))
    flux = (1 + x / 1024).astype(np.float32)
    flux[5] = np.nan
    table["flux"] = flux * (u.electron / u.s)
    table["error"] = (0.1 + x / 4096) * (u.electron / u.s)
    table["quality"] = (x % 8).astype(np.int32)
    return table


def typed(table, root):
    import numpy as np

    from benchmarks.timeseries_support.snapshot import BlobStore, Snapshot, signature

    root.mkdir()
    return signature(Snapshot(BlobStore(root / "blobs", np)).table(table))


def test_AST_replaces_one_statement_and_preserves_other_source_locations(entry):
    assert entry.proof["unaffected_AST_and_locations_exact"] is True
    assert entry.proof["unaffected_statement_count"] > 20
    assert entry.clone_code.co_filename == entry.original.__code__.co_filename
    assert entry.clone_code.co_firstlineno == entry.original.__code__.co_firstlineno
    assert prototype.PRIVATE_NAME not in vars(entry.module)


@pytest.mark.parametrize("operation", [None, "nanmean", "nanmedian"])
def test_whole_original_default_and_explicit_callbacks_exact(entry, tmp_path, operation):
    import numpy as np
    from astropy import units as u

    table = table_fixture()
    callback = None if operation is None else getattr(np, operation)
    expected = entry.original(table, time_bin_size=8.0 * u.s, aggregate_func=callback)
    actual = entry(table, time_bin_size=8.0 * u.s, aggregate_func=callback)
    assert typed(actual, tmp_path / "actual") == typed(expected, tmp_path / "expected")
    assert entry.snapshot()["route"] == "guarded_original_AST_with_gap_block_replacement"
    assert prototype.PRIVATE_NAME not in vars(entry.module)


def test_open_gap_boundaries_duplicates_and_existing_false_mask(entry):
    import numpy as np

    times = np.array([0, 0.5, 1, 1, 2, 3, 3.5, 4, 4, 5], dtype=np.longdouble)
    starts, ends = (
        np.array([-1, 1, 4], dtype=np.longdouble),
        np.array([0, 3, 5], dtype=np.longdouble),
    )
    keep = np.ones(10, dtype=bool)
    keep[2] = False
    state = {"counts": Counter(), "fallbacks": Counter()}
    entry._gap(state, keep, times, starts, ends, np.array([0, 1], dtype=np.intp))
    np.testing.assert_array_equal(
        keep, [True, False, False, True, True, True, False, True, True, True]
    )
    assert state["counts"]["accepted_gap_blocks"] == 1 and not state["fallbacks"]


def test_true_longdouble_neighbors_are_not_coerced_to_float64(entry):
    import numpy as np

    one = np.longdouble(1)
    below, above = np.nextafter(one, np.longdouble(0)), np.nextafter(one, np.longdouble(2))
    times = np.array([0, below, one, above, 2], dtype=np.longdouble)
    keep = np.ones(5, dtype=bool)
    state = {"counts": Counter(), "fallbacks": Counter()}
    entry._gap(
        state,
        keep,
        times,
        np.array([-1, 2], dtype=np.longdouble),
        np.array([one, 3], dtype=np.longdouble),
        np.array([0], dtype=np.intp),
    )
    np.testing.assert_array_equal(keep, [True, True, True, False, True])
    assert state["counts"]["accepted_gap_blocks"] == 1


def test_native_decline_uses_existing_arrays_without_restart(entry, monkeypatch):
    import numpy as np

    monkeypatch.setattr(entry, "native_fn", lambda *args: None)
    times = np.array([0, 1, 2, 3], dtype=np.longdouble)
    keep = np.ones(4, dtype=bool)
    state = {"counts": Counter(), "fallbacks": Counter()}
    entry._gap(
        state,
        keep,
        times,
        np.array([-1, 3], dtype=np.longdouble),
        np.array([0, 4], dtype=np.longdouble),
        np.array([0], dtype=np.intp),
    )
    np.testing.assert_array_equal(keep, [True, False, False, True])
    assert state["counts"]["accepted_gap_blocks"] == 0
    assert state["fallbacks"] == {"native_declined_or_output_domain": 1}


def test_custom_callback_calls_original_once_with_identical_callback_sequence(entry, tmp_path):
    import numpy as np
    from astropy import units as u

    calls = []

    def callback(values):
        calls.append((values.dtype.str, len(values)))
        return np.nanmedian(values)

    table = table_fixture()
    expected = entry.original(table, time_bin_size=8.0 * u.s, aggregate_func=callback)
    reference_calls = list(calls)
    calls.clear()
    actual = entry(table, time_bin_size=8.0 * u.s, aggregate_func=callback)
    assert calls == reference_calls
    assert typed(actual, tmp_path / "actual") == typed(expected, tmp_path / "expected")
    assert entry.snapshot()["fallbacks"] == {"custom_callback": 1}


def test_overlap_warning_uses_genuine_module_registry_and_original_locations(entry, monkeypatch):
    from astropy import units as u

    table = table_fixture()
    kwargs = {
        "time_bin_start": table.time[[0, 8]],
        "time_bin_end": table.time[[10, 20]],
        "aggregate_func": None,
    }
    monkeypatch.delattr(entry.module, "__warningregistry__", raising=False)
    assert entry._entry_guard((table,), kwargs) == "explicit_edges_warning_registry_domain"
    assert "__warningregistry__" not in vars(entry.module)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        entry(table, **kwargs)
    assert any("Overlapping bins" in str(w.message) for w in caught)
    assert all(w.filename == entry.module.__file__ for w in caught)
    assert "__warningregistry__" in vars(entry.module)
    assert prototype.PRIVATE_NAME not in vars(entry.module)
    assert entry.snapshot()["route"] == "original"
    # A scalar positive size alone remains in the permitted entry domain.
    assert entry._entry_guard((table,), {"time_bin_size": 8.0 * u.s}) is None


def test_mixin_warning_is_forwarded_without_clone_registry(entry, monkeypatch):
    import numpy as np
    from astropy import units as u
    from astropy.coordinates import SkyCoord

    table = table_fixture()
    table["position"] = SkyCoord(np.zeros(len(table)), np.zeros(len(table)), unit="deg")
    monkeypatch.delattr(entry.module, "__warningregistry__", raising=False)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        result = entry(table, time_bin_size=8.0 * u.s)
    assert "position" not in result.colnames
    assert any("mix-in type" in str(w.message) for w in caught)
    assert entry.snapshot()["fallbacks"] == {"mixin_or_nonnumeric_column": 1}
    assert "__warningregistry__" in vars(entry.module)


def test_custom_metadata_has_no_extra_copy_callbacks_before_original(entry, tmp_path):
    from astropy import units as u

    calls = []

    class Metadata:
        def __deepcopy__(self, memo):
            calls.append("copy")
            return {"ordinary_after_copy": True}

    table = table_fixture()
    table.meta = {"hook": Metadata()}
    expected = entry.original(table, time_bin_size=8.0 * u.s)
    reference_calls = list(calls)
    calls.clear()
    actual = entry(table, time_bin_size=8.0 * u.s)
    assert calls == reference_calls
    assert entry.snapshot()["fallbacks"] == {"custom_table_metadata": 1}
    assert typed(actual, tmp_path / "actual") == typed(expected, tmp_path / "expected")


@pytest.mark.parametrize("bad_kwargs", [{"time_bin_size": 3}, {"n_bins": 0}])
def test_unsupported_public_failures_keep_original_type_and_message(entry, bad_kwargs):
    table = table_fixture()
    with pytest.raises(Exception) as reference:
        entry.original(table, **bad_kwargs)
    with pytest.raises(type(reference.value)) as actual:
        entry(table, **bad_kwargs)
    assert str(actual.value) == str(reference.value)
    assert entry.snapshot()["route"] == "original"


def test_construction_inside_owned_reducer_scope_keeps_dynamic_reduceat(tmp_path):
    import numpy as np
    from astropy import units as u

    from rastropy import _native, _timeseries_scope

    if not hasattr(_native, "downsample_gap_keep"):
        pytest.skip("201 native export unavailable")
    table = table_fixture(1024)
    expected = _timeseries_scope._AGGREGATE(
        table, time_bin_size=8.0 * u.s, aggregate_func=np.nanmedian
    )
    with _timeseries_scope.accelerate_downsampling() as owner:
        active = prototype.GapEntry(_native, reduction_scope=_timeseries_scope)
        actual = active(table, time_bin_size=8.0 * u.s, aggregate_func=np.nanmedian)
        assert _timeseries_scope._downsample.reduceat is owner.wrapped
    assert typed(actual, tmp_path / "actual") == typed(expected, tmp_path / "expected")
    assert owner.snapshot()["counts"]["accepted"] > 0
    assert active.snapshot()["route"] == "guarded_original_AST_with_gap_block_replacement"


def test_runtime_policy_binding_drift_forwards_genuine_original(entry, monkeypatch):
    from astropy import units as u

    monkeypatch.setattr(entry.reduction_scope, "_numeric_policy", lambda: False)
    entry(table_fixture(), time_bin_size=8.0 * u.s)
    assert entry.snapshot()["fallbacks"] == {"runtime_policy_binding": 1}


def test_bridge_default_retains_original_reducer_and_records_actual_index_counts(
    entry, tmp_path, monkeypatch
):
    from astropy import units as u

    from rastropy import _index_scope, _timeseries_scope
    from rastropy import _timeseries_gap as bridge

    monkeypatch.setattr(bridge, "_COMPILER", None)
    table = table_fixture(rows=512)
    expected = entry.original(table, time_bin_size=8.0 * u.s)
    original_helper = entry.module.reduceat
    actual = bridge.aggregate(entry.original, _timeseries_scope, table, time_bin_size=8.0 * u.s)
    assert entry.module.reduceat is original_helper
    assert _timeseries_scope._ACTIVE is None and _index_scope._ACTIVE is None
    assert typed(actual, tmp_path / "actual") == typed(expected, tmp_path / "expected")
    observed = bridge.snapshot()["index"]
    assert observed["route"] == "fresh_owner"
    assert observed["after"]["restored"] is True
    assert observed["counts_delta"]["accepted"] == 2
