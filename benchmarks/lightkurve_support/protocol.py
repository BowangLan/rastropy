"""Fixed local full-LightCurve cases and producer-reach checks; stdlib only."""

NATIVE_FUNCTIONS = ("downsample_gap_keep", "index_dense_relabel", "default_nanmean_prepare")

KEPLER_SHA = "b648bf31893ab3eca26260d6c3077ac0e650b712823ae1134381d356fdf64cba"
QUALITY_MASK_SHA = "6f245e9879e96f1e4602cda49bd82f253d557ec7afc4af6882a8f160df51dab1"
BASE_OBSERVER_SHA = "76faba97fcb8e020aa1e3e8ab682983572fd06a1e45f08d05662747a75734582"
BYTE_READER_SHA = "d74b7a7fcf8410e8f85f6f1cff04a4eac73e10aae6ac18268c2d3e8da4791020"
VERSIONS = {
    "lightkurve": "2.6.0",
    "astropy": "7.2.4",
    "numpy": "2.5.5",
    "pyerfa": "2.0.1.5",
    "scipy": "1.18.1",
}
CASES = {
    "unfolded_default_bin": {"output_rows": 20, "time_bin_size": "all_defaults_0.5day"},
    "unfolded_documented20min_default_bin": {
        "output_rows": 701,
        "time_bin_size": "20*u.min_parameter_transfer_not_verbatim_notebook",
    },
}
INPUT_COLUMNS = [
    "time",
    "flux",
    "flux_err",
    "quality",
    "timecorr",
    "centroid_col",
    "centroid_row",
    "cadenceno",
    "sap_flux",
    "sap_flux_err",
    "sap_bkg",
    "sap_bkg_err",
    "pdcsap_flux",
    "pdcsap_flux_err",
    "sap_quality",
    "psf_centr1",
    "psf_centr1_err",
    "psf_centr2",
    "psf_centr2_err",
    "mom_centr1",
    "mom_centr1_err",
    "mom_centr2",
    "mom_centr2_err",
    "pos_corr1",
    "pos_corr2",
]
OUTPUT_COLUMNS = INPUT_COLUMNS[:3] + ["time_bin_start", "time_bin_size"] + INPUT_COLUMNS[3:]
MODULE_NAMES = {
    "package": "rastropy",
    "native": "rastropy._native",
    "pipeline": "rastropy._binning_pipeline",
    "index_scope": "rastropy._index_scope",
    "mission_epochs": "rastropy._mission_epochs",
    "runtime_helper": "rastropy._ephemeris",
    "gap_entry": "rastropy._timeseries_gap_entry",
    "reduction_scope": "rastropy._timeseries_scope",
    "original_downsample": "astropy.timeseries.downsample",
    "original_index": "astropy.table.index",
    "lightcurve": "lightkurve.lightcurve",
    "lk_reader": "lightkurve.io.read",
    "lk_kepler": "lightkurve.io.kepler",
    "lk_generic": "lightkurve.io.generic",
    "lk_detect": "lightkurve.io.detect",
    "lk_time": "lightkurve.time",
    "lk_utils": "lightkurve.utils",
    "lk_io": "lightkurve.io",
}
RELEASED_SHA = {
    "lk_io": "d41ab2bb83c34b20686f05a5901e2b8ff3419fa36dd2514cec968f9b61e3bd63",
    "lightcurve": "2903ad16d5a803e0479376435f5b661eb3bf7382e399bb7bfdd32c896ce70751",
    "lk_reader": "bbd060f55d3e63fafd4b24e181fe8346540431495aa21f2a857e7f973241e670",
    "lk_kepler": "c74e176a439ba158bdaeafcd001081f7dc714e571c62329811b71e6f0da9920c",
    "lk_generic": "278cb4648647617d77b904c416e2cb9240f31675203f05411520ca92117ea1c1",
    "lk_detect": "d78e678e77c722dc613113fa679bba560549a3b2143c4e65ed7dd5220c4fb661",
    "lk_time": "3e27e44934c7a4496d608ddc496e0c5828b38bd67d3c91e60d9db5fc6a18eea5",
    "lk_utils": "0b63186cc6aac4b3d6dd49ec0bd25aebc3165423d251e64b1fdb897ca27c5794",
}
FUNCTION_CHECKS = {
    "package": ["accelerate_binning_pipeline"],
    "original_downsample": [
        "aggregate_downsample",
        "reduceat",
        "nanmean_reduceat",
        "_to_relative_longdouble",
    ],
    "original_index": ["SlicedIndex.replace_rows"],
    "lightcurve": [
        "LightCurve.bin",
        "LightCurve.__init__",
        "LightCurve.__getattr__",
        "LightCurve.__setattr__",
        "rmse",
        "rmse_reduceat",
        "nanstd",
        "nanstd_reduceat",
    ],
    "lk_reader": ["read"],
    "lk_kepler": ["read_kepler_lightcurve"],
    "lk_generic": ["read_generic_lightcurve"],
    "lk_detect": ["detect_filetype"],
    "lk_utils": ["KeplerQualityFlags.create_quality_mask"],
    "pipeline": [
        "accelerate_binning_pipeline",
        "BinningPipelineScope.__init__",
        "BinningPipelineScope.__enter__",
        "BinningPipelineScope.__exit__",
        "BinningPipelineScope.snapshot",
    ],
    "index_scope": [
        "accelerate_index_relabeling",
        "IndexRelabelScope.__enter__",
        "IndexRelabelScope.__exit__",
        "IndexRelabelScope.snapshot",
    ],
    "reduction_scope": [
        "_default_mask_class_safe",
        "_default_mask_bytes_safe",
        "_default_arrays",
        "_default_outputs",
        "_default_nanmean",
        "_numeric_policy",
        "_aggregate_code_matches",
        "_guards",
        "DownsamplingScope.__init__",
        "DownsamplingScope.__enter__",
        "DownsamplingScope.__exit__",
        "DownsamplingScope.snapshot",
    ],
}


def signature(value):
    if type(value) is dict:
        return {key: signature(item) for key, item in value.items() if key != "blob"}
    if type(value) is list:
        return [signature(item) for item in value]
    return value


def reach(snapshot, case):
    """Check actual selected producer counters, never infer native calls."""
    assert snapshot["installed"] is snapshot["restored"] is True
    assert snapshot["active"] is False and snapshot["issues"] == []
    assert snapshot["full_state_equivalence_proven"] is False
    assert snapshot["all_attempted_aggregate_calls_counted"] is False
    assert case in CASES
    assert snapshot["mean_requested"] is True
    assert snapshot["reduction_scope_installed_by_this_owner"] is True
    assert snapshot["counts"].get("reached_workpoints", 0) == 2
    records = snapshot["records"]
    assert len(records) == 2
    assert [row["record"] for row in records] == [0, 1]
    assert [r["reducer"] for r in records] == ["original_nanmean_reduceat", "lightkurve_rmse"]
    for row in records:
        assert row["observation"] == "reached_gap_workpoint_only" and row["fallbacks"] == {}
        counts = row["counts"]
        native, empty = counts.get("accepted_gap_blocks", 0), counts.get("no_gap_blocks", 0)
        assert native + empty == 1 and native in (0, 1) and empty in (0, 1)
        assert counts.get("native_attempts", 0) == native
        if native:
            assert counts["rows"] == 14242 and counts["gaps"] > 0
    index = snapshot["index"]
    assert snapshot["index_counts_delta"].get("accepted", 0) == 4
    assert snapshot["index_counts_delta"].get("native_attempts", 0) == 4
    assert index["installed"] is index["restored"] is True
    assert index["active"] is False and index["issues"] == []
    assert index["full_state_equivalence_proven"] is False
    reduction = snapshot["reduction"]
    assert reduction["route"] == "fresh_owner"
    assert reduction["configuration_unchanged_on_reuse"] is True
    before, after = reduction["before"], reduction["after"]
    assert before["default_mean_enabled"] is after["default_mean_enabled"] is True
    assert before["active"] is before["installed"] is before["restored"] is False
    assert before["fallbacks"] == {} and before["issues"] == []
    assert after["installed"] is after["restored"] is True
    assert after["active"] is False and after["issues"] == []
    assert after["full_state_equivalence_proven"] is False
    assert after["original_default_mean_retained"] is False
    assert after["default_mean_postprocessing_original"] is True
    assert all(type(value) is int and value == 0 for value in before["counts"].values())
    assert all(type(value) is int and value == 0 for value in after["counts"].values())
    assert all(type(value) is int and value == 0 for value in reduction["counts_delta"].values())
    expected_fallbacks = {
        "default_mean_array_or_class_domain": 3,
        "function_or_array_domain": 1,
    }
    assert after["fallbacks"] == expected_fallbacks
    expected_keys = {
        "native_attempts",
        "accepted",
        "rows",
        "groups",
        "masked",
        "missing",
        "big_endian",
    }
    assert set(before["default_mean_counts"]) == set(after["default_mean_counts"]) == expected_keys
    assert all(
        type(value) is int and value == 0 for value in before["default_mean_counts"].values()
    )
    counts = after["default_mean_counts"]
    assert all(type(value) is int and value >= 0 for value in counts.values())
    assert counts["native_attempts"] == counts["accepted"] == 21
    assert counts["rows"] == 21 * 14242
    assert counts["masked"] == 20 and counts["big_endian"] == 21
    assert 0 <= counts["missing"] <= 21
    assert 21 <= counts["groups"] <= 21 * CASES[case]["output_rows"]
    assert counts["groups"] % 21 == 0
    assert reduction["default_mean_counts_delta"] == counts
    assert snapshot["reduction_counts_delta"] == {
        "default_mean_attempts": 21,
        "default_mean_accepted": 21,
        "default_mean_rows": 21 * 14242,
        "default_mean_groups": counts["groups"],
    }
    proof = snapshot["AST"]
    assert proof["unaffected_AST_and_locations_exact"] is True
    assert proof["helper_in_code_constants"] is True and proof["original_global_injected"] is False


CASE_KIND = "observed_full_unfolded_Lightkurve_bin_operator"
# Added constructor/owner/transient estimate; hard outer observation remains required.
EXTRA_LIVE_ESTIMATE_BYTES = 64 * 2**20
POLICY = {
    "rounds": 12,
    "warmups_per_role": 1,
    "preflight_calls": 3,
    "resamples": 2000,
    "seed": 20261209,
    "max_RSS_bytes": 384 * 2**20,
    "reserve_bytes": 512 * 2**20,
    "timeout_seconds": 1200,
    "new_call_deadline_seconds": 1100,
    "artifact_limit_bytes": 512 * 2**20,
    "blob_limit_bytes": 480 * 2**20,
    "threads": 1,
    "automatic_retry": False,
}


def counter_baseline(value, case):
    reach(value, case)
    return {
        "counts": value["counts"],
        "records": [
            {key: row[key] for key in ("record", "reducer", "counts", "fallbacks")}
            for row in value["records"]
        ],
        "index_counts_delta": value["index_counts_delta"],
        "index_fallbacks": value["index"]["fallbacks"],
        "reduction_counts_delta": value["reduction_counts_delta"],
        "default_mean_counts_delta": value["reduction"]["default_mean_counts_delta"],
        "default_mean_counts": value["reduction"]["after"]["default_mean_counts"],
        "reduction_legacy_counts_delta": value["reduction"]["counts_delta"],
        "reduction_fallbacks": value["reduction"]["after"]["fallbacks"],
    }


def invoke(bound_bin, case, units):
    if case == "unfolded_default_bin":
        return bound_bin()
    if case == "unfolded_documented20min_default_bin":
        return bound_bin(time_bin_size=20 * units.min)
    raise KeyError(case)


def candidate(bound_bin, case, units, factory, state):
    # Caller clocks this entire boundary, including constructor and both exits.
    state["owner"] = factory(mean=True)
    with state["owner"]:
        return invoke(bound_bin, case, units)


STATISTICS_SHA = "cb33e76a27def120120d3f5deb564d6da8dff452ce2f0cec52b2654f796601ac"

RUNTIME_OBSERVATION_SHA = "b663a5b95900a6304545a092cc2580642410807c4aedceaf92dacd38c6fcdb5e"
