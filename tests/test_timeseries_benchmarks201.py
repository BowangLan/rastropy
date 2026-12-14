"""Prepared functional compound-route gates; no timing or preset-size overrides."""

import copy
from types import SimpleNamespace

import pytest

from benchmarks import timeseries as cli
from benchmarks.timeseries_support import cases, snapshot


@pytest.fixture
def runtime():
    from astropy.timeseries import downsample

    import rastropy.timeseries as facade
    from rastropy import _native, _timeseries_gap, _timeseries_scope

    for name in ("downsample_gap_keep", "index_dense_relabel", "segmented_nan_reduce_f64"):
        assert callable(getattr(_native, name, None)), "201 release build required"
    return facade, downsample, _timeseries_scope, _timeseries_gap


def tiny_public(operation):
    """A small functional test input,not a changed benchmark preset."""
    import numpy as np
    from astropy import units as u
    from astropy.time import Time
    from astropy.timeseries import TimeSeries

    rows = 1024
    offsets = np.arange(rows, dtype=np.float64)
    table = TimeSeries(time=Time(2451545.0, offsets / 86400, format="jd", scale="tdb"))
    flux = (1 + offsets / 1024).astype(np.float32)
    flux[5] = np.nan
    table["flux"] = flux * (u.electron / u.s)
    table["flux_err"] = (0.1 + offsets / 4096) * (u.electron / u.s)
    table["quality"] = (offsets % 8).astype(np.int32)
    spec = {"kind": "generated_public_TimeSeries", "rows": rows, "operation": operation}

    def call(aggregate, helper):
        function = None if operation is None else getattr(np, operation)
        return aggregate(table, time_bin_size=8.0 * u.s, aggregate_func=function)

    return SimpleNamespace(spec=spec, values=None, table=table, call=call)


def observe(table, root):
    import numpy as np

    root.mkdir()
    store = snapshot.BlobStore(root / "blobs", np)
    return snapshot.signature(snapshot.Snapshot(store).table(table))


def test_exact_eight_presets_keep_old_boundaries_and_default_resource_sizes():
    old = {
        "kepler14280_nanmedian_operator",
        "kepler14280_nanmedian_read_operator",
        "generated100k_nanmedian_public",
        "generated1m_nanmedian_public",
        "super10m100k_nanmean_component",
        "super10m100k_nanmedian_component",
    }
    assert set(cases.CASES) == old | {"generated100k_default_public", "generated1m_default_public"}
    for size in ("100k", "1m"):
        default = cases.CASES[f"generated{size}_default_public"]
        median = cases.CASES[f"generated{size}_nanmedian_public"]
        assert default["operation"] is None and median["operation"] == "nanmedian"
        assert {k: v for k, v in default.items() if k != "operation"} == {
            k: v for k, v in median.items() if k != "operation"
        }
    assert cli.POLICY["rounds"] == 12 and cli.POLICY["preflight_calls"] == 3
    assert cli.POLICY["max_RSS_bytes"] == 384 * 2**20
    assert cli.POLICY["automatic_retry"] is False


def test_actual100k_default_and_median_inputs_match_every_typed_descriptor(tmp_path):
    import numpy as np

    median = cases.Fixture("generated100k_nanmedian_public", None)
    default = cases.Fixture("generated100k_default_public", None)
    store = snapshot.BlobStore(tmp_path / "blobs", np)
    left = median.capture_inputs(snapshot.Snapshot(store, save=False))
    right = default.capture_inputs(snapshot.Snapshot(store, save=False))
    assert left == right
    assert left["rows"] == 100000 and len(left["columns"]) == 4


@pytest.mark.parametrize("operation", [None, "nanmedian"])
def test_real_public_compound_output_and_native_counts(runtime, tmp_path, operation):
    facade, helper, owner, gap = runtime
    fixture = tiny_public(operation)
    expected = fixture.call(helper.aggregate_downsample, helper)
    state = {"scope": None}

    def forbidden_default_scope():
        raise AssertionError("benchmark constructed an implicit reducer scope for default")

    factory = forbidden_default_scope if operation is None else owner.accelerate_downsampling
    actual = cli.candidate_call(fixture, facade, helper, factory, state)
    assert observe(actual, tmp_path / "actual") == observe(expected, tmp_path / "expected")
    baseline = cli.whole_check(gap.snapshot(), fixture.spec)
    assert baseline["index_counts_delta"]["accepted"] == 2
    assert baseline["index_counts_delta"]["native_attempts"] == 2
    assert helper.reduceat is owner._EXPECTED_ORIGINAL and owner._ACTIVE is None
    if operation is None:
        assert state["scope"] is None
    else:
        reduction = state["scope"].snapshot()
        cli.scope_check(reduction)
        assert reduction["counts"]["accepted"] == 3
        assert reduction["counts"]["nanmedian"] == 3


def test_real_private_component_keeps_only_the_legacy_helper_scope(runtime):
    import numpy as np

    facade, helper, owner, gap = runtime
    values = np.arange(8192, dtype=np.float64) / 16
    starts = np.arange(0, values.size, 64, dtype=np.intp)

    def call(unused_aggregate, module):
        return module.reduceat(values, starts, np.nanmedian)

    fixture = SimpleNamespace(spec={"operation": "nanmedian"}, values=values, call=call)
    expected = helper.reduceat(values, starts, np.nanmedian)
    before = copy.deepcopy(gap.snapshot())
    state = {"scope": None}
    actual = cli.candidate_call(fixture, facade, helper, owner.accelerate_downsampling, state)
    assert actual.dtype == expected.dtype and actual.tobytes() == expected.tobytes()
    reduction = state["scope"].snapshot()
    cli.scope_check(reduction)
    assert reduction["counts"]["accepted"] == reduction["counts"]["native_attempts"] == 1
    assert reduction["counts"]["rows"] == 8192 and reduction["counts"]["groups"] == 128
    assert gap.snapshot() == before, "private helper role accidentally entered the whole route"


def test_installation_without_actual_index_acceptance_is_not_compound_reach(runtime):
    facade, helper, _, gap = runtime
    fixture = tiny_public(None)
    fixture.call(facade.aggregate_downsample, helper)
    actual = copy.deepcopy(gap.snapshot())
    assert actual["index"]["after"]["installed"] is True
    actual["index"]["counts_delta"]["accepted"] = 0
    with pytest.raises(cli.Unsupported, match="two native indexed gathers"):
        cli.whole_check(actual, fixture.spec)


def test_gap_acceptance_for_wrong_row_count_is_not_compound_reach(runtime):
    facade, helper, _, gap = runtime
    fixture = tiny_public(None)
    fixture.call(facade.aggregate_downsample, helper)
    actual = copy.deepcopy(gap.snapshot())
    actual["counts"] = {
        "accepted_gap_blocks": 1,
        "native_attempts": 1,
        "rows": fixture.spec["rows"] - 1,
        "gaps": 1,
    }
    with pytest.raises(cli.Unsupported, match="complete input"):
        cli.whole_check(actual, fixture.spec)
