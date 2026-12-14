"""Prepared focused component/fixture/snapshot/native-reach checks; never timings."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def test_list_is_science_and_optional_dependency_free():
    script = """import runpy,sys
sys.argv=['benchmarks.default_mean','--list']
runpy.run_module('benchmarks.default_mean',run_name='__main__')
blocked=('numpy','astropy','erfa','rastropy','lightkurve')
assert not any(n==p or n.startswith(p+'.') for p in blocked for n in sys.modules)
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", script], cwd=REPO, capture_output=True, text=True, check=True
    )
    value = json.loads(result.stdout)
    assert len(value["cases"]) == 12
    assert {r["rows"] for r in value["cases"].values()} == {100000, 1000000, 10000000}
    assert all(
        r["generated_not_observed"] and "NOT_whole" in r["kind"] for r in value["cases"].values()
    )


@pytest.mark.parametrize(
    "variant",
    ["f64_native_clean", "f64_bigendian_nan", "f32_native_masked", "f32_bigendian_masked"],
)
def test_actual_operator_native_acceptance_preserves_full_input_output(variant, tmp_path):
    import numpy as np
    import rastropy._native as native
    from astropy.timeseries import downsample

    import rastropy
    from benchmarks import default_mean
    from benchmarks.default_mean_support import cases
    from benchmarks.timeseries_support import snapshot

    assert callable(vars(native).get("default_nanmean_prepare"))  # No all-skipped old binary.
    fixture = cases.Fixture("medium100k_" + variant)
    helper, mean = downsample.reduceat, downsample.nanmean_reduceat
    store = snapshot.BlobStore(tmp_path / "blobs", np)
    before = fixture.capture(fixture.values, snapshot.Snapshot(store), inputs=True)
    expected = downsample.reduceat(fixture.values, fixture.starts, mean)
    gold = fixture.capture(expected, snapshot.Snapshot(store))
    state = {}
    actual = default_mean.candidate(
        downsample,
        fixture.values,
        fixture.starts,
        mean,
        rastropy.accelerate_binning_pipeline,
        state,
    )
    observed = fixture.capture(actual, snapshot.Snapshot(store))
    after = fixture.capture(fixture.values, snapshot.Snapshot(store), inputs=True)
    assert snapshot.signature(observed) == snapshot.signature(gold)
    assert snapshot.signature(after) == snapshot.signature(before)
    assert downsample.reduceat is helper and downsample.nanmean_reduceat is mean
    assert cases.reach(state["owner"].snapshot(), fixture.spec)["reduction_counts_delta"] == {
        "default_mean_attempts": 1,
        "default_mean_accepted": 1,
        "default_mean_rows": 100000,
        "default_mean_groups": 1000,
    }
    assert observed["dtype_metadata"] is None and observed["shares_input_data"] is False
    if fixture.spec["masked"]:
        assert observed["mask"] is not None
        raw, mask = fixture.unwrap(actual)
        assert mask[0] and np.isnan(raw[0])


def test_block_generation_and_payloads_are_exact_across_boundary():
    import struct

    from benchmarks.default_mean_support import cases

    fixture = cases.Fixture("large1m_f32_bigendian_masked")
    raw, mask = fixture.unwrap(fixture.values)
    for row in (0, 52, 53, 96, 97, 99, 100, 21099, 21100, 22299, 22300, 131071, 131072, 999999):
        word = int(raw[row : row + 1].view(">u4")[0])
        if (row // 100) % 223 == 0:
            expected = 0xFFC00456
        elif row % 97 == 0:
            expected = 0x7FC00123
        elif row % 53 == 0:
            expected = 0x80000000
        else:
            expected = int.from_bytes(struct.pack(">f", (row % 2047) / 1024.0 - 0.75), "big")
        assert word == expected
        assert bool(mask[row]) == ((row % 113 == 0) or ((row // 100) % 211 == 0))


def test_native_decline_cannot_be_accepted_as_benchmark_reach():
    import numpy as np
    from astropy.timeseries import downsample

    import rastropy
    from benchmarks.default_mean_support import cases

    fixture = cases.Fixture("medium100k_f64_native_clean")
    fixture.values[1] = np.inf
    expected = downsample.reduceat(fixture.values, fixture.starts, downsample.nanmean_reduceat)
    with rastropy.accelerate_binning_pipeline(mean=True) as owner:
        actual = downsample.reduceat(fixture.values, fixture.starts, downsample.nanmean_reduceat)
    assert actual.dtype == expected.dtype and actual.tobytes() == expected.tobytes()
    with pytest.raises(AssertionError):
        cases.reach(owner.snapshot(), fixture.spec)
