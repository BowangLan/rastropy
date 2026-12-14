"""Independent closed local Lightkurve42-call byte/statistics readback; stdlib only.

A Root outer terminal is mandatory. Local empirical observations are never
publication/population qualification. No scientific reexecution occurs here.
"""

import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path

if __package__:
    from . import protocol
else:
    import protocol


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def pinned(pin):
    path = Path(pin["path"]).resolve()
    assert path.is_file() and path.stat().st_size == pin["bytes"]
    assert sha(path) == pin["sha256"], str(path)
    return path


def load_pin(pin):
    return json.loads(pinned(pin).read_text())


def module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def exact_files(left, right):
    with left.open("rb") as a, right.open("rb") as b:
        while True:
            first, second = a.read(1024 * 1024), b.read(1024 * 1024)
            assert first == second
            if not first:
                return


def compare(current, gold, root, gold_root):
    assert protocol.signature(current) == protocol.signature(gold)
    for row, expected in zip(current["arrays"], gold["arrays"], strict=True):
        exact_files(root / row["blob"]["file"], gold_root / expected["blob"]["file"])


def manifest_checks(value, case, kind):
    assert value["type"] == "lightkurve.lightcurve.KeplerLightCurve"
    assert value["rows"] == (protocol.CASES[case]["output_rows"] if kind == "output" else 14242)
    assert value["colnames"] == (
        protocol.OUTPUT_COLUMNS if kind == "output" else protocol.INPUT_COLUMNS
    )
    assert len(value["arrays"]) == (56 if kind == "output" else 49)
    assert value["required_columns"] == ["time", "flux", "flux_err"]
    assert value["time_format_classes"]["time"] == "lightkurve.time.TimeBKJD"
    columns = {row["name"]: row for row in value["columns"]}
    assert columns["time"]["time"]["format"] == "bkjd"
    assert columns["time"]["time"]["scale"] == "tdb"
    item = [
        row["value"]
        for row in value["meta"]["ordered_items"]
        if row["key"] == {"type": "builtins.str", "value": "QUALITY_MASK"}
    ]
    assert len(item) == 1 and item[0]["type"] == "numpy.ndarray"
    mask = value["arrays"][item[0]["array"]["array_ref"]]
    assert mask["dtype"] == "|b1" and mask["shape"] == [14280]
    assert mask["payload_sha256"] == protocol.QUALITY_MASK_SHA
    alias = value["array_alias_observations"]
    assert alias["producer_only"] is alias["all_distinct_pairs_checked"] is True
    seen = set()
    for pair in alias["nonfalse_pairs"]:
        i, j = pair["left"], pair["right"]
        assert type(i) is type(j) is int and 0 <= j < i < len(value["arrays"])
        assert (i, j) not in seen
        seen.add((i, j))
        assert type(pair["same_object"]) is type(pair["shares_memory"]) is bool
        assert pair["same_object"] or pair["shares_memory"]


def audit_case(selected, root, closed_json, reader):
    assert selected["status"] == "completed_local_case_parity_and_measurement"
    result, own = load_pin(selected["result"]), load_pin(selected["terminal"])
    assert own["returncode"] == 0 and own["resource_violation"] is None and own["no_retry"] is True
    assert own["survivors_at_cleanup"] == own["remaining_after_cleanup"] == []
    assert 0 < own["peak_sampled_owned_RSS_bytes"] <= 384 * 2**20
    assert 0 < own["elapsed_seconds"] <= 1200
    assert result["kind"] == "local_fixed_Lightkurve_comparison"
    assert result["status"] == selected["status"] and result["case"] == selected["case"]
    assert result["all42_exact_outputs_saved"] is result["source_runtime_inputs_unchanged"] is True
    assert result["publication_qualified"] is result["population_coverage_claim"] is False
    assert result["full_state_equivalence_proven"] is False and result["project_votes"] == 0
    assert (
        result["read_inside_clock"] is False
        and result["R_scope_constructor_entry_exit_inside_clock"] is True
    )
    assert (
        result["versions"] == protocol.VERSIONS
        and result["fixture"] == protocol.CASES[selected["case"]]
    )
    assert result["boundary"] == protocol.CASE_KIND and result["policy"] == protocol.POLICY
    assert 0 < result["process_highwater_RSS_KiB"] * 1024 <= 384 * 2**20
    artifacts = pinned(selected["result"]).parent
    assert artifacts.is_relative_to(root)
    plan = load_pin(result["plan"])
    assert plan["case"] == result["case"] and plan["policy"] == protocol.POLICY
    assert plan["kepler"]["sha256"] == protocol.KEPLER_SHA
    assert plan["available_bytes_at_entry"] >= 896 * 2**20
    pinned(plan["kepler"])
    runtime_pins = closed_json(artifacts / "runtime-files.json")
    for pin in (
        plan["source_pins"]
        + runtime_pins
        + list(result["actual_origins"].values())
        + list(result["support_sources"].values())
    ):
        pinned(pin)
    selection = plan["candidate_source"]
    imported = result["candidate_import"]
    assert imported["selection"] == selection
    assert imported["PYTHONPATH_actual"] in (None, "")
    assert imported["rastropy_distribution_metadata_required"] is False
    if selection is None:
        assert imported["mode"] == "default_python_path"
    else:
        assert imported["mode"] == "explicit_pinned_source_checkout"
        checkout, src, package = (Path(selection[key]) for key in ("root", "src", "package"))
        assert src == (checkout / "src").resolve() and package == (src / "rastropy").resolve()
        assert src.is_relative_to(checkout) and package.is_relative_to(src)
        selected_paths = {pinned(pin) for pin in selection["pins"]}
        assert all(pin in plan["source_pins"] for pin in selection["pins"])
        for key, name in protocol.MODULE_NAMES.items():
            if name == "rastropy" or name.startswith("rastropy."):
                actual = pinned(result["actual_origins"][key])
                assert actual.is_relative_to(package) and actual in selected_paths
    expected_names = set(protocol.MODULE_NAMES)
    assert set(result["actual_origins"]) == expected_names
    for key, digest in protocol.RELEASED_SHA.items():
        assert result["actual_origins"][key]["sha256"] == digest
    expected_checks = {
        (protocol.MODULE_NAMES[key], name)
        for key, names in protocol.FUNCTION_CHECKS.items()
        for name in names
    }
    assert {
        (row["module"], row["qualname"]) for row in result["canonical_functions"]
    } == expected_checks
    keys = {name: key for key, name in protocol.MODULE_NAMES.items()}
    assert all(
        row["live_code_equals_pinned_source"] is True
        and row["source"] == result["actual_origins"][keys[row["module"]]]
        for row in result["canonical_functions"]
    )
    assert result["native_builtin_identities_observed"] == list(protocol.NATIVE_FUNCTIONS)
    build = result["native_build"]
    assert (
        build["profile"] == "release"
        and build["opt_level"] == "3"
        and build["debug_assertions"] is False
    )
    support = result["support_sources"]
    assert support["statistics"]["sha256"] == protocol.STATISTICS_SHA
    assert support["snapshot"]["sha256"] == protocol.BASE_OBSERVER_SHA
    assert support["runtime_observation"]["sha256"] == protocol.RUNTIME_OBSERVATION_SHA
    assert support["protocol"]["sha256"] == sha(Path(protocol.__file__).resolve())
    stats = module(pinned(support["statistics"]), "_LC203_exact_statistics")
    assert (stats.ROUNDS, stats.RESAMPLES, stats.SEED) == (12, 2000, 20261209)
    assert result["schedule"] == [list(row) for row in stats.schedule()]
    cache, count = {}, 0
    inputs = closed_json(artifacts / "inputs.json")
    count += reader.arrays_in_manifest(inputs, artifacts, cache)
    manifest_checks(inputs, selected["case"], "input")
    gold, samples = None, {role: [] for role in stats.ROLES}
    cpu = {key: {role: [] for role in stats.ROLES} for key in ("process_cpu_ns", "thread_cpu_ns")}
    assert len(result["calls"]) == 42
    for ident, (call, order) in enumerate(zip(result["calls"], stats.schedule(), strict=True)):
        assert call == closed_json(artifacts / f"call-{ident:02}.json")
        assert (call["stage"], call["round"], call["position"], call["role"]) == order
        assert call["call_id"] == ident and call["exception"] is None and call["warnings"] == []
        for flag in (
            "GC_enabled_before",
            "GC_disabled_during_clock",
            "GC_restored",
            "warning_filters_restored",
            "input_unchanged",
            "original_helper_restored",
            "exact_output_and_descriptor_parity",
            "diagnostics_outside_clocks",
        ):
            assert call[flag] is True
        assert 0 < call["process_highwater_RSS_KiB"] * 1024 <= 384 * 2**20
        clock = call["clocks"]
        for stem, key in (
            ("wall", "wall_ns"),
            ("process", "process_cpu_ns"),
            ("thread", "thread_cpu_ns"),
        ):
            assert (
                type(clock[key]) is int
                and clock[key] == clock[stem + "_end_ns"] - clock[stem + "_begin_ns"] > 0
            )
        assert (
            clock["CPU_brackets_include_clock_call_overhead"]
            is clock["no_overhead_subtraction"]
            is True
        )
        assert call["runtime_before"]["pid"] == call["runtime_after"]["pid"]
        assert all(
            call[key]["CPU_affinity"] == [plan["cpu"]]
            for key in ("runtime_before", "runtime_after")
        )
        for key in ("input_before_manifest", "input_after_manifest", "output_manifest"):
            path = pinned(call[key])
            assert path.parent == artifacts
            value = closed_json(path)
            count += reader.arrays_in_manifest(value, artifacts, cache)
            kind = "output" if key == "output_manifest" else "input"
            manifest_checks(value, selected["case"], kind)
            if kind == "input":
                compare(value, inputs, artifacts, artifacts)
            elif gold is None:
                assert call["stage"] == "preflight" and call["role"] == "A1"
                gold = value
            else:
                compare(value, gold, artifacts, artifacts)
        if call["role"] == "R":
            assert (
                protocol.counter_baseline(call["pipeline"], selected["case"])
                == result["pipeline_counter_baseline"]
            )
        else:
            assert call["pipeline"] is None
        if call["stage"] == "timed":
            samples[call["role"]].append(clock["wall_ns"])
            for key in cpu:
                cpu[key][call["role"]].append(clock[key])
    computed = stats.summarize(samples)
    computed["publication_qualified"] = False
    assert computed == result["statistics"]
    assert {key: stats.summarize(values) for key, values in cpu.items()} == result[
        "CPU_diagnostic_statistics"
    ]
    assert {path.resolve() for path in (artifacts / "blobs").glob("*.npy")} == set(cache)
    assert len(cache) == result["blob_files"]
    assert (
        sum(path.stat().st_size for path in cache)
        == result["blob_bytes"]
        <= protocol.POLICY["blob_limit_bytes"]
    )
    assert (
        sum(path.stat().st_size for path in artifacts.rglob("*") if path.is_file())
        <= protocol.POLICY["artifact_limit_bytes"]
    )
    assert count == 49 + 42 * (49 + 49 + 56)
    return {
        "case": result["case"],
        "typed_array_references_checked": count,
        "unique_blobs": len(cache),
        "all42_outputs_and_84_input_before_after_manifests_checked": True,
        "statistics": computed,
        "actual_pipeline_counter_baseline": result["pipeline_counter_baseline"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--terminal", type=Path, required=True)
    parser.add_argument("--expected-terminal-sha256", required=True)
    parser.add_argument(
        "--byte-reader-source",
        type=Path,
        required=True,
        help="Frozen stdlib NPY helper with intrinsic SHA,d74b7a7f...",
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    assert not sys.flags.optimize and not args.output.exists()
    report = {
        "schema": 1,
        "status": "started",
        "scientific_imports_or_reexecution": False,
        "publication_qualified": False,
        "population_coverage_claim": False,
        "project_votes": 0,
        "full_state_equivalence_proven": False,
    }
    try:
        assert sha(args.terminal) == args.expected_terminal_sha256
        assert sha(args.byte_reader_source) == protocol.BYTE_READER_SHA
        reader = module(args.byte_reader_source, "_LC203_frozen_stdlib_NPY_reader")
        terminal = json.loads(args.terminal.read_text())
        assert terminal["kind"] == "Root_closed_Lightkurve203_CLI_terminal_receipt"
        assert terminal["terminal_collected"] is terminal["no_retry"] is True
        assert terminal["worker_exit_code"] == terminal["outer_exit_code"] == 0
        assert (
            terminal["owned_process_tree_empty"]
            is terminal["source_runtime_input_pins_unchanged"]
            is True
        )
        closed = {str(Path(pin["path"]).resolve()): pin for pin in terminal["closed_artifact_pins"]}
        for pin in closed.values():
            pinned(pin)

        def closed_json(path):
            return load_pin(closed[str(Path(path).resolve())])

        process_pin = next(
            pin for pin in closed.values() if Path(pin["path"]).name == "process-result.json"
        )
        phase = Path(process_pin["path"]).parent
        process = load_pin(process_pin)
        assert process["returncode"] == 0 and process["resource_violation"] is None
        assert process["owned_tree_empty"] is process["owned_group_empty"] is True
        assert closed_json(phase / "continuity-after.json")["unchanged"] is True
        outer = closed_json(phase / "plan.json")
        assert outer["phase"] == "benchmark"
        assert outer["policy"] == {
            "CPU": 1,
            "owned_RSS_MiB": 384,
            "reserve_MiB": 512,
            "entry_MiB": 896,
            "deadline_seconds": 1200,
            "automatic_retry": False,
        }
        assert 0 < terminal["elapsed_seconds"] == process["elapsed_seconds"] <= 1200
        assert (
            terminal["peak_owned_process_tree_RSS_bytes"] == process["sampled_peak_tree_RSS_bytes"]
        )
        assert 0 < process["sampled_peak_tree_RSS_bytes"] <= 384 * 2**20
        for pin in outer["input_files"]:
            pinned(pin)
        root = args.root.resolve()
        summary = closed_json(root / "summary.json")
        assert summary["kind"] == "local_Lightkurve_comparison_summary"
        assert summary["serial_execution"] is summary["private_publication_gates_unchanged"] is True
        assert summary["publication_qualified"] is summary["population_coverage_claim"] is False
        assert summary["project_votes"] == 0 and summary["policy"] == protocol.POLICY
        selected = summary["results"]
        assert 1 <= len(selected) <= 2 and len({row["case"] for row in selected}) == len(selected)
        assert all(row["case"] in protocol.CASES for row in selected)
        if "summary" in terminal:
            assert pinned(terminal["summary"]) == root / "summary.json"
        else:
            assert len(selected) == 1 and terminal["result"] == selected[0]["result"]
        cases = [audit_case(row, root, closed_json, reader) for row in selected]
        report.update(
            status="independently_checked_local_Lightkurve_CLI_all42_outputs_and_statistics",
            terminal_sha256=args.expected_terminal_sha256,
            cases=cases,
            producer_only=[
                "live original class/layout/ownership/alias/unit/meta state, "
                "native execution and restoration",
                "warnings, runtime observations and pinned scientific source-code checks",
            ],
            unresolved=[
                "full hidden/hardware/GC/allocation/reflection state and all-domain equivalence",
                "whole-population coverage, speed publication and release qualification",
            ],
        )
    except BaseException as error:
        report.update(
            status="failed_or_incomplete_independent_readback_no_qualification",
            exception_type=type(error).__module__ + "." + type(error).__qualname__,
            exception_message=str(error),
        )
        args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
        raise
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
