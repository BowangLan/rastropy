"""Behavioral boundaries of the original-function pipeline owner."""

import warnings

import numpy as np
import pytest
from astropy import units as u
from astropy.time import Time
from astropy.timeseries import TimeSeries, aggregate_downsample, downsample

from rastropy import _binning_pipeline as pipeline


def series(duplicates=False):
    seconds = np.arange(512, dtype=np.float64)
    if duplicates:
        seconds //= 2
    result = TimeSeries(time=Time(2451545.0, seconds / 86400, format="jd", scale="tdb"))
    result["flux"] = np.cos(np.arange(512) / 17) * u.electron / u.s
    result["quality"] = np.arange(512, dtype=np.int32) % 7
    return result


def signature(table):
    result = []
    for name in table.colnames:
        value = table[name]
        if isinstance(value, Time):
            words = (
                value.jd1.dtype.str,
                value.jd1.tobytes(),
                value.jd2.dtype.str,
                value.jd2.tobytes(),
                value.format,
                value.scale,
            )
        else:
            array = np.asarray(value)
            words = (array.dtype.str, array.shape, array.tobytes(), str(value.unit))
        result.append((name, type(value), words))
    return type(table), result


@pytest.mark.parametrize("duplicates", [False, True])
def test_explicit_open_gaps_and_exact_boundary_ties_keep_full_original_result(duplicates):
    data = series(duplicates)
    before = signature(data)
    start = data.time[0] + np.arange(0, 240, 16) * u.s
    arguments = dict(time_bin_start=start, time_bin_end=start + 8 * u.s)
    expected = aggregate_downsample(data, **arguments)
    with pipeline.accelerate_binning_pipeline() as owner:
        actual = aggregate_downsample(data, **arguments)
    assert signature(actual) == signature(expected)
    assert signature(data) == before
    state = owner.snapshot()
    assert len(state["records"]) == 1
    assert state["records"][0]["counts"]["accepted_gap_blocks"] == 1
    # This sparse boolean selection creates a SlicedIndex view rather than
    # invoking a second replace_rows; count actual calls, not table slices.
    assert state["index_counts_delta"]["accepted"] == 1


def test_original_warning_globals_registry_and_message_are_preserved(monkeypatch):
    data = series()
    start = data.time[0] + np.array([0.0, 40.0, 80.0]) * u.s
    arguments = dict(time_bin_start=start, time_bin_end=start + 60 * u.s)
    owner = pipeline.accelerate_binning_pipeline()
    monkeypatch.delattr(downsample, "__warningregistry__", raising=False)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("default")
        expected = aggregate_downsample(data, **arguments)
        expected_warnings = [(w.category, str(w.message), w.filename, w.lineno) for w in caught]
        expected_registry = dict(downsample.__warningregistry__)
        assert expected_warnings
        caught.clear()
        # Keep the same filter-version epoch for an exact registry comparison.
        del downsample.__warningregistry__
        with owner:
            actual = aggregate_downsample(data, **arguments)
        assert [
            (w.category, str(w.message), w.filename, w.lineno) for w in caught
        ] == expected_warnings
        assert downsample.__warningregistry__ == expected_registry
    assert signature(actual) == signature(expected)


@pytest.mark.parametrize(
    "arguments",
    [
        dict(time_bin_size="wrong"),
        dict(time_bin_size=-1 * u.s),
        dict(n_bins=0),
        dict(unexpected=True),
        {},
    ],
)
def test_specified_argument_and_boundary_failures_match_type_and_message(arguments):
    data = series()

    def failed():
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                aggregate_downsample(data, **arguments)
            except Exception as error:
                return (
                    type(error),
                    str(error),
                    [(w.category, str(w.message), w.filename, w.lineno) for w in caught],
                )
        raise AssertionError("fixture must exercise a genuine original failure")

    expected = failed()
    with pipeline.accelerate_binning_pipeline():
        actual = failed()
    assert actual == expected


def test_local_monitoring_on_the_new_owner_is_passive_before_native():
    import sys

    if not hasattr(sys, "monitoring"):
        pytest.skip("CPython monitoring requires Python 3.12+")
    tool = next((i for i in range(6) if sys.monitoring.get_tool(i) is None), None)
    if tool is None:
        pytest.skip("no free CPython monitoring tool")
    code = pipeline.BinningPipelineScope._at_workpoint.__code__
    sys.monitoring.use_tool_id(tool, "rastropy-pipeline-local-monitoring")
    try:
        sys.monitoring.set_local_events(tool, code, sys.monitoring.events.LINE)
        data = series()
        expected = aggregate_downsample(data, time_bin_size=8 * u.s)
        with pipeline.accelerate_binning_pipeline() as owner:
            assert not owner.installed
            actual = aggregate_downsample(data, time_bin_size=8 * u.s)
        assert signature(actual) == signature(expected)
        assert owner.snapshot()["records"] == []
    finally:
        sys.monitoring.set_local_events(tool, code, 0)
        sys.monitoring.free_tool_id(tool)


def test_optional_vendor_module_trap_is_declined_without_attribute_queries(monkeypatch):
    import sys

    queried = []

    class Trap:
        def __getattribute__(self, name):
            queried.append(name)
            raise AssertionError('untrusted optional module getter')

    monkeypatch.setitem(sys.modules, 'lightkurve.lightcurve', Trap())
    assert pipeline._vendor_functions() == []
    assert queried == []


def test_original_function_name_drift_enters_passive(monkeypatch):
    original_code = aggregate_downsample.__code__
    monkeypatch.setattr(aggregate_downsample, '__name__', 'renamed_original')
    with pipeline.accelerate_binning_pipeline() as owner:
        assert not owner.installed and owner.unsupported_reason
        assert aggregate_downsample.__code__ is original_code
