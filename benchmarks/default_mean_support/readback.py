# ruff: noqa: E402
"""Independent stdlib-only closed default-mean all42 payload/statistics audit.

A Root terminal receipt is mandatory. Refused cases never acquire parity/speed.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from benchmarks.default_mean_support import cases
else:
    from . import cases
# Authenticate reused stdlib adapters before their functions are imported.
if sys.flags.optimize:
    raise RuntimeError("unoptimized Python required for independent readback")
_REUSED_STD_SOURCES = (
    (
        "lightkurve_support/readback.py",
        "942f7fad43cfe0d4ca71308eeaf53e9b5cb362aeeca51f03f9b6021618c667c1",
    ),
    (
        "lightkurve_support/protocol.py",
        "ae1bf5a0bffcf0f42d6d938c65b0390cee4e2939d26f243c310d1c290cf958df",
    ),
)
for _relative, _expected in _REUSED_STD_SOURCES:
    _path = Path(__file__).resolve().parents[1] / _relative
    assert hashlib.sha256(_path.read_bytes()).hexdigest() == _expected
from benchmarks.lightkurve_support.readback import exact_files, load_pin, module, pinned, sha

BYTE_READER_SHA = "d74b7a7fcf8410e8f85f6f1cff04a4eac73e10aae6ac18268c2d3e8da4791020"
TREE_CONTROLLER_SHA = "99480602562afec1534a8928083134ea70e0f126288e87d37c7ebbe59cabcc4f"


def controller_outcome(terminal, process, continuity, controller_sha):
    """Check the pinned controller's closure and distinct worker/outer exits."""
    assert controller_sha == TREE_CONTROLLER_SHA
    worker, outer = terminal["worker_exit_code"], terminal["outer_exit_code"]
    assert type(worker) is type(outer) is type(process["returncode"]) is int
    assert worker == process["returncode"]
    assert process["owned_tree_empty"] is process["owned_group_empty"] is True
    assert continuity["unchanged"] is True
    # run_tree_phase.py deliberately maps every child/resource/monitor failure
    # to outer2. Its exit is not the worker's exit except for a clean child0.
    success = (
        worker == 0
        and process["resource_violation"] is None
        and process["owned_group_empty"]
        and process["parent_exception"] is None
        and continuity["unchanged"]
    )
    expected_outer = 0 if success else 2
    assert outer == expected_outer
    return {
        "worker_exit_code": worker,
        "outer_exit_code": outer,
        "controller_success": success,
        "resource_violation": process["resource_violation"],
        "parent_exception": process["parent_exception"],
    }


def signature(value):
    if type(value) is dict:
        return {k: signature(v) for k, v in value.items() if k != "blob"}
    if type(value) is list:
        return [signature(v) for v in value]
    return value


def compare(actual, gold, root):
    assert signature(actual) == signature(gold)
    for a, b in zip(actual["arrays"], gold["arrays"], strict=True):
        left, right = (root / a["blob"]["file"]).resolve(), (root / b["blob"]["file"]).resolve()
        if left != right:
            exact_files(left, right)


def manifest(value, spec, kind):
    assert value["kind"] == kind and value["dtype_metadata"] is None
    size = spec["rows"] if kind == "input" else spec["groups"]
    assert value["public_shape"] == [size]
    expected = "astropy.utils.masked.core.MaskedNDArray" if spec["masked"] else "numpy.ndarray"
    assert value["type"] == expected
    data = value["arrays"][value["data"]["array_ref"]]
    dtype = spec["dtype"] if kind == "input" else "=f8"
    if dtype.startswith("="):
        dtype = ("<" if sys.byteorder == "little" else ">") + dtype[1:]
    assert data["dtype"] == dtype and data["shape"] == [size]
    assert value["mask"] is None if not spec["masked"] else value["mask"] is not None
    if value["mask"] is not None:
        m = value["arrays"][value["mask"]["array_ref"]]
        assert m["dtype"] == "|b1" and m["shape"] == [size]
    if kind == "input":
        starts = value["arrays"][value["starts"]["array_ref"]]
        assert starts["shape"] == [spec["groups"]] and starts["dtype"] == (
            "<i8" if sys.byteorder == "little" else ">i8"
        )
    else:
        assert value["starts"] is None
        assert value["shares_input_data"] is value["shares_input_mask"] is False
    assert set(value["public_flags"]) == {
        "C_CONTIGUOUS",
        "F_CONTIGUOUS",
        "OWNDATA",
        "WRITEABLE",
        "ALIGNED",
        "WRITEBACKIFCOPY",
    }
    assert all(type(v) is bool for v in value["public_flags"].values())


def audit_case(selected, root, closed_json, reader):
    if selected.get("terminal") is None:
        assert selected["status"] == "unsupported"
        assert selected["reason"] == "384MiB+512MiB entry headroom unavailable"
        return {
            "case": selected["case"],
            "status": "prelaunch_headroom_refusal_producer_observation",
            "complete_parity": False,
            "speed_qualification": False,
            "retained_typed_references_checked": 0,
        }
    own = load_pin(selected["terminal"])
    assert own["no_retry"] is True
    assert own["remaining_after_cleanup"] == []
    result = None if selected.get("result") is None else load_pin(selected["result"])
    if selected["status"] != "completed_local_case_parity_and_measurement":
        # Partial/refused evidence is retained and checked without upgrading it.
        artifact = root / selected["case"] / "artifacts"
        cache = {}
        refs = 0
        if artifact.is_dir():
            for p in sorted(artifact.glob("*.json")):
                value = closed_json(p)
                if type(value) is dict and "arrays" in value:
                    refs += reader.arrays_in_manifest(value, artifact, cache)
            for p in artifact.rglob("*.npy"):
                reader.npy_record(p)
        return {
            "case": selected["case"],
            "status": selected["status"],
            "complete_parity": False,
            "speed_qualification": False,
            "retained_typed_references_checked": refs,
            "local_resource_violation": own["resource_violation"],
            "reason": None if result is None else result.get("reason"),
            "no_trimming_retry_or_oracle_substitution_claimed": True,
        }
    assert own["returncode"] == 0 and own["resource_violation"] is None
    assert (
        own["survivors_at_cleanup"] == [] and 0 < own["peak_sampled_owned_RSS_bytes"] <= 384 * 2**20
    )
    assert 0 < own["elapsed_seconds"] <= 1200
    spec = cases.CASES[selected["case"]]
    assert result["kind"] == "local_fixed_default_mean_component" and result["fixture"] == spec
    assert result["status"] == selected["status"] and result["case"] == selected["case"]
    assert result["boundary"] == cases.KIND and result["policy"] == cases.POLICY
    assert result["versions"] == cases.VERSIONS
    assert (
        result["project_votes"] == 0
        and result["publication_qualified"]
        is result["population_coverage_claim"]
        is result["full_state_equivalence_proven"]
        is False
    )
    assert (
        result["R_scope_constructor_entry_exit_inside_clock"] is True
        and result["input_generation_inside_clock"] is False
    )
    assert result["all42_exact_outputs_saved"] is result["source_runtime_inputs_unchanged"] is True
    artifact = pinned(selected["result"]).parent
    assert artifact.is_relative_to(root)
    plan = load_pin(result["plan"])
    assert plan["case"] == selected["case"] and plan["policy"] == cases.POLICY
    assert plan["available_bytes_at_entry"] >= 896 * 2**20
    for pin in (
        plan["source_pins"]
        + closed_json(artifact / "runtime-files.json")
        + list(result["actual_origins"].values())
        + list(result["support_sources"].values())
    ):
        pinned(pin)
    imported = result["candidate_import"]
    assert imported["selection"] == plan["candidate_source"]
    assert (
        imported["PYTHONPATH_actual"] in (None, "")
        and imported["rastropy_distribution_metadata_required"] is False
    )
    selection = plan["candidate_source"]
    if selection is not None:
        package = Path(selection["package"])
        assert package == (Path(selection["root"]) / "src/rastropy").resolve()
        expected = {str(pinned(row)) for row in selection["pins"]}
        for k, pin in result["actual_origins"].items():
            if k not in ("original", "masked"):
                p = pinned(pin)
                assert p.is_relative_to(package) and str(p) in expected
    assert (
        result["actual_origins"]["original"]["sha256"]
        == "8264807e647dc498bd4c953a196b92a524a4ed64bc91c10aa14cf4c25797211c"
    )
    build = result["native_build"]
    assert (
        build["profile"] == "release"
        and build["opt_level"] == "3"
        and build["debug_assertions"] is False
    )
    assert all(
        row["live_code_equals_pinned_source"] is True for row in result["canonical_functions"]
    )
    expected_functions = {
        ("astropy.timeseries.downsample", "reduceat"),
        ("astropy.timeseries.downsample", "nanmean_reduceat"),
        ("astropy.timeseries.downsample", "aggregate_downsample"),
        ("rastropy", "accelerate_binning_pipeline"),
        ("rastropy._binning_pipeline", "accelerate_binning_pipeline"),
        ("rastropy._binning_pipeline", "BinningPipelineScope.__enter__"),
        ("rastropy._binning_pipeline", "BinningPipelineScope.__exit__"),
    }
    assert {
        (row["module"], row["qualname"]) for row in result["canonical_functions"]
    } == expected_functions
    source_keys = {
        "astropy.timeseries.downsample": "original",
        "rastropy": "package",
        "rastropy._binning_pipeline": "pipeline",
    }
    assert all(
        row["source"] == result["actual_origins"][source_keys[row["module"]]]
        for row in result["canonical_functions"]
    )
    support = result["support_sources"]
    assert all(support[key]["sha256"] == digest for key, digest in cases.SUPPORT_SHA.items())
    assert support["cases"]["sha256"] == sha(Path(cases.__file__))
    stats = module(pinned(support["statistics"]), "_DefaultMean203_exact_statistics")
    assert (stats.ROUNDS, stats.RESAMPLES, stats.SEED) == (12, 2000, 20261209)
    assert result["schedule"] == [list(row) for row in stats.schedule()]
    inputs = closed_json(artifact / "inputs.json")
    manifest(inputs, spec, "input")
    cache = {}
    refs = reader.arrays_in_manifest(inputs, artifact, cache)
    gold = None
    samples = {r: [] for r in stats.ROLES}
    cpu = {k: {r: [] for r in stats.ROLES} for k in ("process_cpu_ns", "thread_cpu_ns")}
    assert len(result["calls"]) == 42
    for ident, (call, order) in enumerate(zip(result["calls"], stats.schedule(), strict=True)):
        assert call == closed_json(artifact / f"call-{ident:02}.json")
        assert (
            call["call_id"] == ident
            and (call["stage"], call["round"], call["position"], call["role"]) == order
        )
        assert call["exception"] is None and call["warnings"] == []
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
        clocks = call["clocks"]
        for stem, key in (
            ("wall", "wall_ns"),
            ("process", "process_cpu_ns"),
            ("thread", "thread_cpu_ns"),
        ):
            assert (
                type(clocks[key]) is int
                and clocks[key] == clocks[stem + "_end_ns"] - clocks[stem + "_begin_ns"] > 0
            )
        assert (
            clocks["CPU_brackets_include_clock_call_overhead"]
            is clocks["no_overhead_subtraction"]
            is True
        )
        assert all(
            call[k]["CPU_affinity"] == [plan["cpu"]] for k in ("runtime_before", "runtime_after")
        )
        for k in ("input_before_manifest", "input_after_manifest", "output_manifest"):
            path = pinned(call[k])
            assert path.parent == artifact
            value = closed_json(path)
            refs += reader.arrays_in_manifest(value, artifact, cache)
            if k != "output_manifest":
                manifest(value, spec, "input")
                compare(value, inputs, artifact)
            else:
                manifest(value, spec, "output")
                if gold is None:
                    assert order[0] == "preflight" and order[3] == "A1"
                    gold = value
                else:
                    compare(value, gold, artifact)
        if call["role"] == "R":
            assert cases.reach(call["pipeline"], spec) == result["native_counter_baseline"]
        else:
            assert call["pipeline"] is None
        if call["stage"] == "timed":
            samples[call["role"]].append(clocks["wall_ns"])
            for key in cpu:
                cpu[key][call["role"]].append(clocks[key])
    computed = stats.summarize(samples)
    computed["publication_qualified"] = False
    assert computed == result["statistics"]
    assert {k: stats.summarize(v) for k, v in cpu.items()} == result["CPU_diagnostic_statistics"]
    assert {p.resolve() for p in (artifact / "blobs").glob("*.npy")} == set(cache)
    assert (
        len(cache) == result["blob_files"]
        and sum(p.stat().st_size for p in cache) == result["blob_bytes"] <= 480 * 2**20
    )
    assert sum(p.stat().st_size for p in artifact.rglob("*") if p.is_file()) <= 512 * 2**20
    return {
        "case": selected["case"],
        "status": "all42_numeric_and_selected_state_comparisons_checked",
        "typed_references_checked": refs,
        "unique_blobs": len(cache),
        "statistics": computed,
        "native_counter_baseline": result["native_counter_baseline"],
        "full_state_equivalence_proven": False,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "terminal", "byte-reader-source", "output"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--expected-terminal-sha256", required=True)
    args = p.parse_args()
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
        assert sha(args.byte_reader_source) == BYTE_READER_SHA
        reader = module(args.byte_reader_source, "_DefaultMean203_frozen_NPY_reader")
        terminal = json.loads(args.terminal.read_text())
        assert terminal["kind"] == "Root_closed_default_mean203_component_terminal_receipt"
        assert terminal["terminal_collected"] is terminal["no_retry"] is True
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
        assert process["owned_tree_empty"] is process["owned_group_empty"] is True
        continuity = closed_json(phase / "continuity-after.json")
        assert continuity["unchanged"] is True
        outer = closed_json(phase / "plan.json")
        assert outer["phase"] == "benchmark" and outer["policy"] == {
            "CPU": 1,
            "owned_RSS_MiB": 384,
            "reserve_MiB": 512,
            "entry_MiB": 896,
            "deadline_seconds": 1200,
            "automatic_retry": False,
        }
        launch = closed_json(phase / "launch.json")
        controller = controller_outcome(
            terminal, process, continuity, launch["controller_sha256"]
        )
        assert (
            terminal["peak_owned_process_tree_RSS_bytes"] == process["sampled_peak_tree_RSS_bytes"]
        )
        for source_pin in outer["input_files"]:
            pinned(source_pin)
        assert 0 < terminal["elapsed_seconds"] == process["elapsed_seconds"] <= 1200
        root = args.root.resolve()
        summary = closed_json(root / "summary.json")
        assert (
            summary["kind"] == "local_default_mean_component_summary"
            and summary["policy"] == cases.POLICY
        )
        assert summary["serial_execution"] is True and summary["project_votes"] == 0
        assert summary["publication_qualified"] is summary["population_coverage_claim"] is False
        selected = summary["results"]
        assert 1 <= len(selected) <= 12 and len({r["case"] for r in selected}) == len(selected)
        assert all(r["case"] in cases.CASES for r in selected)
        if all(r["status"] == "completed_local_case_parity_and_measurement" for r in selected):
            assert controller["controller_success"] is True
            assert process["returncode"] == 0 and process["resource_violation"] is None
            assert 0 < process["sampled_peak_tree_RSS_bytes"] <= 384 * 2**20
        observations = [audit_case(r, root, closed_json, reader) for r in selected]
        report.update(
            status="independently_checked_closed_default_mean_component_outputs_and_refusals",
            cases=observations,
            controller=controller,
            terminal_sha256=args.expected_terminal_sha256,
            all_selected_cases_completed=all(
                r["status"] == "completed_local_case_parity_and_measurement" for r in selected
            ),
            producer_only=[
                "live classes/layout/metadata/aliases; execution/warnings/restoration/counters"
            ],
            unresolved=[
                "all-domain/full-FENV/errno/private/GC/refcount/allocation/signal/"
                "reflection equivalence",
                "whole-workflow/population/release qualification",
            ],
        )
    except BaseException as exc:
        report.update(
            status="failed_or_incomplete_readback",
            exception_type=type(exc).__name__,
            exception_message=str(exc),
        )
        args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
        raise
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
