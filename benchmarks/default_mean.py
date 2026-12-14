"""Twelve generated default-mean OPERATOR components, never whole-project votes.

Public list/parent import no science. Each case retains all42 outputs and bytes.
"""

from __future__ import annotations

import argparse
import gc
import importlib
import importlib.metadata
import inspect
import json
import os
import resource
import signal
import subprocess
import sys
import time
import types
import warnings
from pathlib import Path

from .default_mean_support import cases
from .lightkurve import canonical, source_selection, warning_rows
from .timeseries import (
    THREAD_ENV,
    Unsupported,
    check_pins,
    error_record,
    pin,
    repo_pins,
    write_json,
)
from .timeseries_support import runtime_observation, snapshot, statistics

REPO = Path(__file__).resolve().parents[1]
POLICY = cases.POLICY
MODULES = {
    "package": "rastropy",
    "native": "rastropy._native",
    "pipeline": "rastropy._binning_pipeline",
    "reduction_scope": "rastropy._timeseries_scope",
    "gap_entry": "rastropy._timeseries_gap_entry",
    "index_scope": "rastropy._index_scope",
    "runtime_helper": "rastropy._ephemeris",
    "original": "astropy.timeseries.downsample",
    "masked": "astropy.utils.masked.core",
}


def rss_bytes():
    return next(
        int(row.split()[1]) * 1024
        for row in Path("/proc/self/status").read_text().splitlines()
        if row.startswith("VmRSS:")
    )


def candidate(helper, values, starts, mean, factory, state):
    state["owner"] = factory(mean=True)
    with state["owner"]:
        return helper.reduceat(values, starts, mean)


def worker(plan_path):
    plan = json.loads(plan_path.read_text())
    out = Path(plan["artifacts"])
    out.mkdir()
    entry = time.monotonic_ns()
    rows = []
    store = None
    samples = {r: [] for r in statistics.ROLES}
    cpu = {k: {r: [] for r in statistics.ROLES} for k in ("process_cpu_ns", "thread_cpu_ns")}
    result = {
        "schema": 1,
        "kind": "local_fixed_default_mean_component",
        "status": "started",
        "case": plan["case"],
        "fixture": cases.CASES[plan["case"]],
        "boundary": cases.KIND,
        "policy": POLICY,
        "plan": pin(plan_path),
        "calls": rows,
        "schedule": statistics.schedule(),
        "R_scope_constructor_entry_exit_inside_clock": True,
        "input_generation_inside_clock": False,
        "publication_qualified": False,
        "population_coverage_claim": False,
        "project_votes": 0,
        "full_state_equivalence_proven": False,
    }

    def event(kind, **fields):
        with (out / "events.jsonl").open("a") as stream:
            stream.write(
                json.dumps(
                    {
                        "sequence": event.sequence,
                        "event": kind,
                        "monotonic_ns": time.monotonic_ns(),
                        **fields,
                    },
                    sort_keys=True,
                )
                + "\n"
            )
        event.sequence += 1

    event.sequence = 0
    try:
        if sys.flags.optimize or os.environ.get("PYTHONOPTIMIZE") not in (None, "0"):
            raise Unsupported("unoptimized Python required")
        assert plan["policy"] == POLICY and plan["case"] in cases.CASES
        os.sched_setaffinity(0, {plan["cpu"]})
        assert all(os.environ.get(k) == "1" for k in THREAD_ENV)
        check_pins(plan["source_pins"])
        with warnings.catch_warnings(record=True) as caught:
            import numpy as np
            from astropy.table.index import SlicedIndex
            from astropy.timeseries import downsample

            original_helper, mean, original_code = (
                downsample.reduceat,
                downsample.nanmean_reduceat,
                downsample.aggregate_downsample.__code__,
            )
            original_index = vars(SlicedIndex)["replace_rows"]
            selection = plan["candidate_source"]
            if os.environ.get("PYTHONPATH") not in (None, ""):
                raise Unsupported("empty PYTHONPATH required")
            if selection is not None:
                check_pins(selection["pins"])
                assert not any(n == "rastropy" or n.startswith("rastropy.") for n in sys.modules)
                sys.path.insert(0, selection["src"])
            importlib.import_module("rastropy.timeseries")
            modules = {k: importlib.import_module(n) for k, n in MODULES.items()}
            factory = modules["package"].accelerate_binning_pipeline
            try:
                inspect.signature(factory).bind(mean=True)
            except TypeError as exc:
                raise Unsupported("public mean=True pipeline unavailable") from exc
        result["preparation_warnings"] = warning_rows(caught)
        result["versions"] = {k: importlib.metadata.version(k) for k in cases.VERSIONS}
        if result["versions"] != cases.VERSIONS:
            raise Unsupported("unsupported core dependency versions")
        origins = {k: pin(m.__file__) for k, m in modules.items()}
        result["actual_origins"] = origins
        if selection is not None:
            expected = {p["path"] for p in selection["pins"]}
            for k, n in MODULES.items():
                if n == "rastropy" or n.startswith("rastropy."):
                    path = Path(origins[k]["path"])
                    assert path.is_relative_to(Path(selection["package"])) and str(path) in expected
        result["candidate_import"] = {
            "selection": selection,
            "PYTHONPATH_actual": os.environ.get("PYTHONPATH"),
            "rastropy_distribution_metadata_required": False,
        }
        if (
            origins["original"]["sha256"]
            != "8264807e647dc498bd4c953a196b92a524a4ed64bc91c10aa14cf4c25797211c"
        ):
            raise Unsupported("genuine Astropy downsample source differs")
        result["canonical_functions"] = [
            canonical(modules[k], name, origins[k])
            for k, name in (
                ("original", "reduceat"),
                ("original", "nanmean_reduceat"),
                ("original", "aggregate_downsample"),
                ("package", "accelerate_binning_pipeline"),
                ("pipeline", "accelerate_binning_pipeline"),
                ("pipeline", "BinningPipelineScope.__enter__"),
                ("pipeline", "BinningPipelineScope.__exit__"),
            )
        ]
        native = modules["native"]
        fn = vars(native).get("default_nanmean_prepare")
        if not (
            type(fn) is types.BuiltinFunctionType
            and fn.__self__ is native
            and fn.__module__ == "rastropy._native"
            and fn.__name__ == "default_nanmean_prepare"
        ):
            raise Unsupported("actual native default mean preparation unavailable")
        build = native.build_info()
        result["native_build"] = build
        if (
            build.get("profile") != "release"
            or build.get("opt_level") != "3"
            or build.get("debug_assertions")
        ):
            raise Unsupported("release native required")
        planning = cases.Fixture.planning_bytes(result["fixture"])
        base = rss_bytes()
        result["resource_preflight"] = {
            "base_RSS_bytes": base,
            **planning,
            "estimated_live_bytes": base
            + planning["input_payload_bytes"]
            + planning["additional_estimate_bytes"],
            "hard_controller_cap_required": True,
        }
        if result["resource_preflight"]["estimated_live_bytes"] > POLICY["max_RSS_bytes"]:
            raise Unsupported(
                "fixed-size planning resource refusal; no generation, trimming or retry"
            )
        fixture = cases.Fixture(plan["case"])
        store = snapshot.BlobStore(out / "blobs", np, POLICY["blob_limit_bytes"])
        inputs = fixture.capture(fixture.values, snapshot.Snapshot(store), inputs=True)
        write_json(out / "inputs.json", inputs)
        input_signature = snapshot.signature(inputs)
        result["support_sources"] = {
            k: pin(m.__file__)
            for k, m in (
                ("statistics", statistics),
                ("snapshot", snapshot),
                ("runtime_observation", runtime_observation),
                ("cases", cases),
            )
        }
        for key, expected in cases.SUPPORT_SHA.items():
            if result["support_sources"][key]["sha256"] != expected:
                raise Unsupported("fixed snapshot/statistics/runtime helper source differs: " + key)
        runtime_paths = {
            Path(m.__file__).resolve()
            for m in list(sys.modules.values())
            if getattr(m, "__file__", None) and Path(m.__file__).is_file()
        }
        runtime_pins = [pin(p) for p in sorted(runtime_paths)]
        write_json(out / "runtime-files.json", runtime_pins)
        if not gc.isenabled():
            raise Unsupported("enabled entry GC required")
        gold = None
        baseline = None
        for stage, round_number, position, role in statistics.schedule():
            if time.monotonic_ns() - entry >= POLICY["new_call_deadline_seconds"] * 10**9:
                raise TimeoutError("new-call deadline reached; incomplete fixed matrix retained")
            assert downsample.reduceat is original_helper and downsample.nanmean_reduceat is mean
            assert downsample.aggregate_downsample.__code__ is original_code
            assert vars(SlicedIndex)["replace_rows"] is original_index
            assert (
                modules["pipeline"]._ACTIVE
                is modules["reduction_scope"]._ACTIVE
                is modules["index_scope"]._ACTIVE
                is None
            )
            check_pins(plan["source_pins"] + runtime_pins)
            ident = len(rows)
            before = fixture.capture(fixture.values, snapshot.Snapshot(store), inputs=True)
            before_path = out / f"input-before-{ident:02}.json"
            write_json(before_path, before)
            assert snapshot.signature(before) == input_signature
            event(
                "call_started",
                call_id=ident,
                stage=stage,
                round=round_number,
                position=position,
                role=role,
            )
            collected = gc.collect()
            assert gc.isenabled()
            filters = list(warnings.filters)
            state = {"owner": None}
            value = error = None
            with warnings.catch_warnings(record=True) as caught:
                gc.disable()
                runtime_before = runtime_observation.snapshot()
                begin = runtime_observation.start_clock()
                try:
                    value = (
                        candidate(downsample, fixture.values, fixture.starts, mean, factory, state)
                        if role == "R"
                        else downsample.reduceat(fixture.values, fixture.starts, mean)
                    )
                except BaseException as exc:
                    error = exc
                finally:
                    try:
                        clocks = runtime_observation.stop_clock(begin)
                        runtime_after = runtime_observation.snapshot()
                    finally:
                        gc.enable()
            after = fixture.capture(fixture.values, snapshot.Snapshot(store), inputs=True)
            after_path = out / f"input-after-{ident:02}.json"
            write_json(after_path, after)
            output_path = None
            equal = False
            if error is None:
                output = fixture.capture(value, snapshot.Snapshot(store))
                output_path = out / f"output-{ident:02}.json"
                write_json(output_path, output)
                if gold is None:
                    assert stage == "preflight" and role == "A1"
                    gold = output
                equal = snapshot.signature(output) == snapshot.signature(gold)
            pipeline = None if state["owner"] is None else state["owner"].snapshot()
            row = {
                "call_id": ident,
                "stage": stage,
                "round": round_number,
                "position": position,
                "role": role,
                "clocks": clocks,
                "runtime_before": runtime_before,
                "runtime_after": runtime_after,
                "GC_collected_before_clock": collected,
                "GC_enabled_before": True,
                "GC_disabled_during_clock": True,
                "GC_restored": gc.isenabled(),
                "warning_filters_restored": warnings.filters == filters,
                "warnings": warning_rows(caught),
                "exception": None if error is None else error_record(error),
                "input_before_manifest": pin(before_path),
                "input_after_manifest": pin(after_path),
                "output_manifest": None if output_path is None else pin(output_path),
                "pipeline": pipeline,
                "input_unchanged": snapshot.signature(after) == input_signature,
                "original_helper_restored": downsample.reduceat is original_helper
                and downsample.nanmean_reduceat is mean
                and downsample.aggregate_downsample.__code__ is original_code
                and vars(SlicedIndex)["replace_rows"] is original_index,
                "exact_output_and_descriptor_parity": equal,
                "diagnostics_outside_clocks": True,
                "process_highwater_RSS_KiB": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            }
            rows.append(row)
            write_json(out / f"call-{ident:02}.json", row)
            event(
                "call_completed",
                call_id=ident,
                stage=stage,
                role=role,
                clocks=clocks,
                exception=row["exception"],
            )
            assert error is None, row["exception"]
            assert row["input_unchanged"] and row["original_helper_restored"] and equal
            assert row["GC_restored"] and row["warning_filters_restored"] and row["warnings"] == []
            assert 0 < row["process_highwater_RSS_KiB"] * 1024 <= POLICY["max_RSS_bytes"]
            if role == "R":
                try:
                    actual = cases.reach(pipeline, fixture.spec)
                except (AssertionError, KeyError, TypeError) as exc:
                    raise Unsupported(
                        "default mean acceptance/schema not admitted; no fallback timing"
                    ) from exc
                if baseline is None:
                    assert stage == "preflight"
                    baseline = actual
                assert actual == baseline, "default mean native counters drifted"
            else:
                assert pipeline is None
            if stage == "timed":
                samples[role].append(clocks["wall_ns"])
                for key in cpu:
                    cpu[key][role].append(clocks[key])
            del value, output
        assert len(rows) == 42
        result.update(
            status="completed_local_case_parity_and_measurement",
            statistics=statistics.summarize(samples),
            CPU_diagnostic_statistics={k: statistics.summarize(v) for k, v in cpu.items()},
            native_counter_baseline=baseline,
            all42_exact_outputs_saved=True,
        )
        result["statistics"]["publication_qualified"] = False
        check_pins(plan["source_pins"] + runtime_pins)
        result["source_runtime_inputs_unchanged"] = True
    except (Unsupported, ImportError) as exc:
        result.update(status="unsupported", reason=str(exc))
    except BaseException as exc:
        result.update(status="failed_or_incomplete", failure=error_record(exc))
    finally:
        if store is not None:
            result.update(
                blob_bytes=store.total_bytes, blob_files=len(list(store.root.glob("*.npy")))
            )
        result["worker_elapsed_ns"] = time.monotonic_ns() - entry
        result["process_highwater_RSS_KiB"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        if result["process_highwater_RSS_KiB"] * 1024 > POLICY["max_RSS_bytes"]:
            result.update(status="failed_or_incomplete", reason="actual RSS highwater exceeded cap")
        projected = (
            sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
            + len(json.dumps(result).encode())
            + 4096
        )
        if projected > POLICY["artifact_limit_bytes"]:
            result.update(
                status="failed_or_incomplete", reason="artifact cap exceeded; all bytes retained"
            )
        write_json(out / "result.json", result)
        event("worker_finished", status=result["status"])
    return (
        0
        if result["status"] == "completed_local_case_parity_and_measurement"
        else 2
        if result["status"] == "unsupported"
        else 1
    )


def run_bounded(plan_path, case_root):
    """202 controller pattern; command targets this new module only."""
    import psutil

    env = dict(os.environ, PYTHONPATH="", PYTHONHASHSEED="0", **{k: "1" for k in THREAD_ENV})
    cmd = [sys.executable, "-B", "-m", "benchmarks.default_mean", "--_worker", str(plan_path)]
    started = time.monotonic()
    peak = 0
    violation = None
    survivors = []
    with (
        (case_root / "stdout.txt").open("xb") as stdout,
        (case_root / "stderr.txt").open("xb") as stderr,
    ):
        child = subprocess.Popen(
            cmd,
            cwd=REPO,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=stdout,
            stderr=stderr,
            start_new_session=True,
        )
        root = psutil.Process(child.pid)
        observed = {child.pid: root}
        try:
            while True:
                try:
                    observed.update({p.pid: p for p in root.children(recursive=True)})
                except psutil.NoSuchProcess:
                    pass
                rss = 0
                for p in observed.values():
                    try:
                        rss += p.memory_info().rss
                    except (psutil.NoSuchProcess, psutil.ZombieProcess):
                        pass
                peak = max(peak, rss)
                if rss > POLICY["max_RSS_bytes"]:
                    violation = "sampled_owned_process_tree_RSS_exceeded"
                if time.monotonic() - started > POLICY["timeout_seconds"]:
                    violation = "outer_deadline_exceeded"
                if violation is not None:
                    try:
                        os.killpg(child.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                if child.poll() is not None:
                    break
                time.sleep(0.05)
        except KeyboardInterrupt:
            violation = "parent_interrupted"
        finally:
            if child.poll() is None:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            code = child.wait()
            for p in observed.values():
                try:
                    if p.is_running() and p.status() != psutil.STATUS_ZOMBIE:
                        survivors.append(p.pid)
                        p.kill()
                except psutil.NoSuchProcess:
                    pass
            _, alive = psutil.wait_procs(list(observed.values()), timeout=5)
    return {
        "command": cmd,
        "returncode": code,
        "elapsed_seconds": time.monotonic() - started,
        "peak_sampled_owned_RSS_bytes": peak,
        "resource_violation": violation,
        "survivors_at_cleanup": survivors,
        "remaining_after_cleanup": [p.pid for p in alive],
        "RSS_sampling_interval_seconds": 0.05,
        "sampled_RSS_is_not_continuous_kernel_enforcement": True,
        "no_retry": True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choose = parser.add_mutually_exclusive_group()
    choose.add_argument("--list", action="store_true")
    choose.add_argument("--case", choices=cases.CASES)
    choose.add_argument("--all", action="store_true")
    parser.add_argument("--source-root", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--cpu", type=int)
    parser.add_argument("--_worker", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args._worker is not None:
        raise SystemExit(worker(args._worker))
    if args.list:
        print(
            json.dumps(
                {
                    "cases": cases.CASES,
                    "policy": POLICY,
                    "versions": cases.VERSIONS,
                    "boundary": cases.KIND,
                },
                indent=2,
            )
        )
        return
    if not args.case and not args.all:
        parser.error("select --list, --case or --all")
    if args.output is None or args.output.exists():
        parser.error("--output must be fresh")
    if sys.platform != "linux" or not hasattr(os, "sched_getaffinity"):
        parser.error("Linux affinity/RSS controller required")
    try:
        import psutil

        selection = source_selection(args.source_root)
    except (ImportError, OSError, ValueError) as exc:
        parser.error(str(exc))
    allowed = os.sched_getaffinity(0)
    cpu = min(allowed) if args.cpu is None else args.cpu
    if cpu not in allowed:
        parser.error("CPU not allowed")
    root = args.output.resolve()
    root.mkdir(parents=True)
    sources = repo_pins()
    if selection is not None:
        merged = {r["path"]: r for r in sources + selection["pins"]}
        sources = [merged[k] for k in sorted(merged)]
    results = []
    for case in cases.CASES if args.all else [args.case]:
        case_root = root / case
        case_root.mkdir()
        available = psutil.virtual_memory().available
        if available < POLICY["max_RSS_bytes"] + POLICY["reserve_bytes"]:
            results.append(
                {
                    "case": case,
                    "status": "unsupported",
                    "reason": "384MiB+512MiB entry headroom unavailable",
                }
            )
            continue
        plan = {
            "schema": 1,
            "case": case,
            "cpu": cpu,
            "policy": POLICY,
            "candidate_source": selection,
            "source_pins": sources,
            "available_bytes_at_entry": available,
            "artifacts": str(case_root / "artifacts"),
        }
        path = case_root / "plan.json"
        write_json(path, plan)
        terminal = run_bounded(path, case_root)
        write_json(case_root / "terminal.json", terminal)
        actual = case_root / "artifacts/result.json"
        value = (
            json.loads(actual.read_text())
            if actual.is_file()
            else {"status": "failed_or_incomplete"}
        )
        status = value["status"]
        if (
            terminal["resource_violation"]
            or terminal["survivors_at_cleanup"]
            or terminal["remaining_after_cleanup"]
            or (terminal["returncode"] != 0 and status != "unsupported")
        ):
            status = "failed_or_incomplete"
        results.append(
            {
                "case": case,
                "status": status,
                "result": pin(actual) if actual.is_file() else None,
                "terminal": pin(case_root / "terminal.json"),
            }
        )
        if terminal["resource_violation"] == "parent_interrupted":
            break
    summary = {
        "schema": 1,
        "kind": "local_default_mean_component_summary",
        "results": results,
        "policy": POLICY,
        "serial_execution": True,
        "publication_qualified": False,
        "population_coverage_claim": False,
        "project_votes": 0,
    }
    write_json(root / "summary.json", summary)
    print(json.dumps(summary, indent=2))
    raise SystemExit(
        1
        if any(r["status"] == "failed_or_incomplete" for r in results)
        else 2
        if any(r["status"] == "unsupported" for r in results)
        else 0
    )


if __name__ == "__main__":
    main()
