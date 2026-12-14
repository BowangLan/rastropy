"""Run bounded local time-series comparisons: python -m benchmarks.timeseries.

Fixed inputs, complete exact output preflights and twelve balanced A/A/R rounds.
Local empirical results are distinct from separately admitted publication gates.
Scientific dependencies are imported only in the bounded child process.
"""

from __future__ import annotations

import argparse
import gc
import importlib
import importlib.metadata
import json
import os
import resource
import signal
import subprocess
import sys
import time
import traceback
import urllib.request
import warnings
from pathlib import Path

from .timeseries_support import cases, runtime_observation, snapshot, statistics

REPO = Path(__file__).resolve().parents[1]
THREAD_ENV = (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "RAYON_NUM_THREADS",
)
POLICY = {
    "rounds": 12,
    "warmups_per_role": 1,
    "preflight_calls": 3,
    "resamples": 2000,
    "seed": 20261209,
    "max_RSS_bytes": 384 * 2**20,
    "timeout_seconds": 1200,
    "new_call_deadline_seconds": 1100,
    "artifact_limit_bytes": 512 * 2**20,
    "blob_limit_bytes": 480 * 2**20,
    "threads": 1,
    "automatic_retry": False,
}
KEPLER_URL = "https://raw.githubusercontent.com/astropy/astropy-data/268364ef8954367a4d3defadd6bf5fc8b1445542/timeseries/kplr010666592-2009131110544_slc.fits"


class Unsupported(RuntimeError):
    """An unsupported runtime is never counted as a passing acceleration."""


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def pin(path):
    path = Path(path).resolve()
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": snapshot.sha(path)}


def check_pins(pins):
    for row in pins:
        if pin(row["path"]) != row:
            raise RuntimeError("source/runtime/input changed: " + row["path"])


def repo_pins():
    paths = {
        p
        for pattern in ("src/**/*.py", "rust/**/*.rs", "benchmarks/**/*.py")
        for p in REPO.glob(pattern)
    }
    paths.update(
        REPO / name
        for name in ("pyproject.toml", "uv.lock", "Cargo.toml", "Cargo.lock", "build.rs")
    )
    return [pin(p) for p in sorted(paths) if p.is_file()]


def kepler_input(args, root):
    if args.kepler is not None:
        path = args.kepler.resolve()
    elif args.fetch_kepler:
        path = root / "kepler-original.fits"
        # Explicit network opt-in, one immutable public file, no service query.
        size = 0
        with urllib.request.urlopen(KEPLER_URL, timeout=30) as response, path.open("xb") as stream:
            while block := response.read(1024 * 1024):
                size += len(block)
                if size > 16 * 2**20:
                    raise ValueError("official input exceeds the fixed16MiB acquisition bound")
                stream.write(block)
    else:
        return None
    if (
        not path.is_file()
        or path.stat().st_size != 1457280
        or snapshot.sha(path) != cases.KEPLER_SHA
    ):
        raise ValueError("Kepler file differs from the exact official14280-row fixture")
    return path


def error_record(error):
    return {
        "class": type(error).__module__ + "." + type(error).__qualname__,
        "message": str(error),
        "traceback": "".join(traceback.format_exception(type(error), error, error.__traceback__)),
    }


def scope_check(value):
    if value is None:
        raise Unsupported("explicit reducer route produced no scope observation")
    if value["active"] or not value["installed"] or not value["restored"] or value["issues"]:
        raise Unsupported("scope was passive or did not restore its original helper")
    if value["counts"].get("accepted", 0) <= 0 or value["counts"].get("native_attempts", 0) <= 0:
        raise Unsupported("no native reductions accepted on the exact full fixture")


def candidate_call(fixture, facade, helper, factory, state):
    """Clocked candidate boundary;default never constructs a reducer scope."""
    if fixture.spec["operation"] is None:
        return fixture.call(facade.aggregate_downsample, helper)
    state["scope"] = factory()
    with state["scope"]:
        return fixture.call(facade.aggregate_downsample, helper)


def whole_check(value, spec):
    """Require actual compound reach,with separate producer counters."""
    if not isinstance(value, dict) or value.get("route") != (
        "guarded_original_AST_with_gap_block_replacement"
    ):
        raise Unsupported("public case did not enter the guarded whole route")
    if value["fallbacks"] or not value["AST"]["unaffected_AST_and_locations_exact"]:
        raise Unsupported("gap route fell back or lacks the preserved-source relation")
    counts, index = value["counts"], value["index"]
    if counts.get("accepted_gap_blocks", 0) + counts.get("no_gap_blocks", 0) != 1:
        raise Unsupported("public case lacks one observed gap-block decision")
    if counts.get("accepted_gap_blocks", 0) and (
        counts.get("native_attempts") != 1
        or counts.get("rows") != spec["rows"]
        or counts.get("gaps", 0) <= 0
    ):
        raise Unsupported("gap acceptance counts do not match the complete input")
    if (
        index["route"] != "fresh_owner"
        or not index["after"]["installed"]
        or not index["after"]["restored"]
        or index["after"]["active"]
        or index["after"]["issues"]
        or index["counts_delta"].get("accepted", 0) != 2
        or index["counts_delta"].get("native_attempts", 0) != 2
    ):
        raise Unsupported("two native indexed gathers and complete owner restoration required")
    before, after = index["before"], index["after"]
    for key in set(before["counts"]) | set(after["counts"]):
        assert index["counts_delta"][key] == after["counts"].get(key, 0) - before["counts"].get(
            key, 0
        )
    return {
        "gap_counts": counts,
        "gap_fallbacks": value["fallbacks"],
        "index_counts_delta": index["counts_delta"],
        "index_fallbacks": after["fallbacks"],
    }


def worker(plan_path):
    plan = json.loads(plan_path.read_text())
    output = Path(plan["artifacts"])
    output.mkdir()
    entry = time.monotonic_ns()
    rows, sample = [], {role: [] for role in statistics.ROLES}
    result = {
        "schema_version": 1,
        "kind": "local_fixed_timeseries_comparison",
        "status": "started",
        "case": plan["case"],
        "fixture": cases.CASES[plan["case"]],
        "policy": POLICY,
        "plan": pin(plan_path),
        "calls": rows,
        "schedule": statistics.schedule(),
        "publication_qualified": False,
        "population_coverage_claim": False,
        "project_votes": 0,
        "full_state_equivalence_proven": False,
        "limitations": [
            "case-specific empirical parity only",
            "live class/layout/ownership and scope counts are producer observations",
            "NPY preserves dtype/shape/bytes,not ownership or execution state",
            "full FENV/errno/private state,traps,signals,GC/allocator/refcount timing "
            "and reflection are unresolved",
            "runtime telemetry does not identify a causal source of noise "
            "and never filters samples",
        ],
    }
    events = output / "events.jsonl"

    def event(kind, **fields):
        with events.open("a") as stream:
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
            stream.flush()
        event.sequence += 1

    event.sequence = 0
    try:
        if sys.flags.optimize or os.environ.get("PYTHONOPTIMIZE") not in (None, "0"):
            raise Unsupported("unoptimized Python is required for all parity assertions")
        if not hasattr(os, "sched_setaffinity") or sys.platform != "linux":
            raise Unsupported("bounded CPU/RSS controller currently requires Linux")
        os.sched_setaffinity(0, {plan["cpu"]})
        if os.sched_getaffinity(0) != {plan["cpu"]} or any(
            os.environ.get(k) != "1" for k in THREAD_ENV
        ):
            raise Unsupported("single-CPU/single-thread admission failed")
        check_pins(plan["source_pins"])
        import numpy as np
        from astropy.table.index import SlicedIndex
        from astropy.timeseries import aggregate_downsample as reference
        from astropy.timeseries import downsample

        try:
            scope_module = importlib.import_module("rastropy._timeseries_scope")
            facade = importlib.import_module("rastropy.timeseries")
            gap_bridge = gap_entry = index_scope = None
            if result["fixture"]["kind"] != (
                "generated_private_reduceat_component_NOT_whole_public_workflow"
            ):
                gap_bridge = importlib.import_module("rastropy._timeseries_gap")
                gap_entry = importlib.import_module("rastropy._timeseries_gap_entry")
                index_scope = importlib.import_module("rastropy._index_scope")
        except (ImportError, AttributeError) as error:
            raise Unsupported("installed candidate lacks the downsampling scope") from error
        if not all(
            hasattr(scope_module, name)
            for name in (
                "_NATIVE",
                "_downsample",
                "_EXPECTED_ORIGINAL",
                "accelerate_downsampling",
                "_ACTIVE",
            )
        ):
            raise Unsupported("installed scope lacks the required ownership contract")
        native = scope_module._NATIVE
        if not callable(getattr(native, "build_info", None)):
            raise Unsupported("installed native module lacks release build metadata")
        if not all(hasattr(facade, name) for name in ("_ORIGINAL", "aggregate_downsample")):
            raise Unsupported("installed facade lacks the required public boundary")
        build = native.build_info()
        if (
            build.get("profile") != "release"
            or build.get("debug_assertions")
            or build.get("opt_level") != "3"
        ):
            raise Unsupported("build a release extension with uv run maturin develop --release")
        if (
            scope_module._downsample is not downsample
            or scope_module._EXPECTED_ORIGINAL is not downsample.reduceat
            or facade._ORIGINAL is not reference
        ):
            raise Unsupported("original helper/facade bindings differ from the scope contract")
        for fn_name in ("segmented_nan_reduce_f32", "segmented_nan_reduce_f64"):
            if not callable(vars(native).get(fn_name)):
                raise Unsupported("installed native extension lacks " + fn_name)
        original_helper = downsample.reduceat
        original_index_replace = vars(SlicedIndex)["replace_rows"]
        original_bindings = {
            name: vars(downsample)[name]
            for name in (
                "reduceat",
                "aggregate_downsample",
                "nanmean_reduceat",
                "_to_relative_longdouble",
            )
        }
        factory = scope_module.accelerate_downsampling
        np_functions = (np.nanmean, np.nanmedian)
        result["native_build"] = build
        result["versions"] = {
            name: importlib.metadata.version(name)
            for name in ("rastropy", "astropy", "numpy", "pyerfa", "scipy")
        }
        origin_modules = [
            ("scope", scope_module),
            ("native", native),
            ("facade", facade),
            ("original_downsample", downsample),
        ]
        if gap_bridge is not None:
            origin_modules += [
                ("gap_bridge", gap_bridge),
                ("gap_entry", gap_entry),
                ("index_scope", index_scope),
            ]
        result["actual_origins"] = {name: pin(module.__file__) for name, module in origin_modules}
        if plan["kepler"] is not None:
            check_pins([plan["kepler"]])
        with warnings.catch_warnings(record=True) as prep_warnings:
            if result["fixture"]["kind"].startswith("observed"):
                warnings.filterwarnings("ignore", message="All-NaN slice encountered")
            fixture = cases.Fixture(
                plan["case"], None if plan["kepler"] is None else Path(plan["kepler"]["path"])
            )
        result["preparation_warnings"] = [
            {
                "class": snapshot.name(w.message),
                "message": str(w.message),
                "filename": w.filename,
                "lineno": w.lineno,
            }
            for w in prep_warnings
        ]
        assert not prep_warnings, "unexpected preparation warnings"
        store = snapshot.BlobStore(output / "blobs", np, POLICY["blob_limit_bytes"])
        inputs = fixture.capture_inputs(snapshot.Snapshot(store))
        write_json(output / "inputs.json", inputs)
        input_signature = snapshot.signature(inputs)
        # Freeze the actually loaded scientific source/shared objects too.
        runtime_paths = {
            Path(module.__file__).resolve()
            for module in list(sys.modules.values())
            if getattr(module, "__file__", None) and Path(module.__file__).is_file()
        }
        runtime_pins = [pin(p) for p in sorted(runtime_paths)]
        write_json(output / "runtime-files.json", runtime_pins)
        if not gc.isenabled():
            raise Unsupported("enabled entry GC required")
        gc.collect()
        rss = next(
            int(line.split()[1]) * 1024
            for line in Path("/proc/self/status").read_text().splitlines()
            if line.startswith("VmRSS:")
        )
        estimate = rss + result["fixture"]["extra_live_estimate_bytes"] + 2 * 2**20
        result["resource_preflight"] = {
            "current_RSS_bytes": rss,
            "estimated_live_bytes": estimate,
            "planning_estimate_is_not_upper_bound": True,
            "hard_controller_cap_required": True,
        }
        if estimate > POLICY["max_RSS_bytes"]:
            raise Unsupported("fixed resource preflight exceeds384MiB; no trimming or retry")
        gold, scope_gold, whole_gold = None, None, None
        for stage, round_number, position, role in statistics.schedule():
            if (time.monotonic_ns() - entry) / 1e9 >= POLICY["new_call_deadline_seconds"]:
                raise RuntimeError("new-call deadline exceeded; no automatic retry")
            assert all(vars(downsample)[k] is v for k, v in original_bindings.items())
            assert (np.nanmean, np.nanmedian) == np_functions and scope_module._ACTIVE is None
            assert index_scope is None or index_scope._ACTIVE is None
            assert (
                snapshot.signature(fixture.capture_inputs(snapshot.Snapshot(store, save=False)))
                == input_signature
            )
            check_pins(plan["source_pins"] + runtime_pins)
            if plan["kepler"] is not None:
                check_pins([plan["kepler"]])
            ident = len(rows)
            event(
                "call_started",
                call_id=ident,
                stage=stage,
                round=round_number,
                position=position,
                role=role,
            )
            collected = gc.collect()
            call_state, value, error = {"scope": None}, None, None
            filters_before = list(warnings.filters)
            with warnings.catch_warnings(record=True) as caught:
                if fixture.spec["kind"].startswith("observed"):
                    warnings.filterwarnings("ignore", message="All-NaN slice encountered")
                gc.disable()
                before = runtime_observation.snapshot()
                begin = runtime_observation.start_clock()
                try:
                    if role == "R":
                        value = candidate_call(fixture, facade, downsample, factory, call_state)
                    else:
                        value = fixture.call(reference, downsample)
                except BaseException as exc:
                    error = exc
                finally:
                    try:
                        clocks = runtime_observation.stop_clock(begin)
                        after = runtime_observation.snapshot()
                    finally:
                        gc.enable()
            row = {
                "call_id": ident,
                "stage": stage,
                "round": round_number,
                "position": position,
                "role": role,
                "clocks": clocks,
                "runtime_before": before,
                "runtime_after": after,
                "diagnostics_outside_clocks": True,
                "GC_collected_before_clock": collected,
                "GC_disabled_during_clock": True,
                "GC_restored": gc.isenabled(),
                "warning_filters_restored": warnings.filters == filters_before,
                "warnings": [
                    {
                        "class": snapshot.name(w.message),
                        "message": str(w.message),
                        "filename": w.filename,
                        "lineno": w.lineno,
                    }
                    for w in caught
                ],
                "scope": None if call_state["scope"] is None else call_state["scope"].snapshot(),
                "gap_index": gap_bridge.snapshot()
                if role == "R" and fixture.values is None
                else None,
                "exception": None if error is None else error_record(error),
            }
            rows.append(row)
            if value is not None:
                captured = fixture.capture_output(value, snapshot.Snapshot(store))
                manifest = output / f"output-{ident:02}.json"
                write_json(manifest, captured)
                row["output_manifest"] = pin(manifest)
                exact = {"output": snapshot.signature(captured), "warnings": row["warnings"]}
                if gold is None:
                    assert (stage, role) == ("preflight", "A1")
                    gold = exact
                row["exact_output_and_descriptor_parity"] = exact == gold
            row["input_unchanged"] = (
                snapshot.signature(fixture.capture_inputs(snapshot.Snapshot(store, save=False)))
                == input_signature
            )
            row["original_helper_restored"] = (
                downsample.reduceat is original_helper
                and scope_module._ACTIVE is None
                and (index_scope is None or index_scope._ACTIVE is None)
                and vars(SlicedIndex)["replace_rows"] is original_index_replace
            )
            row["process_highwater_RSS_KiB"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            write_json(output / f"call-{ident:02}.json", row)
            event(
                "call_completed",
                **{
                    key: row[key]
                    for key in (
                        "call_id",
                        "stage",
                        "round",
                        "position",
                        "role",
                        "clocks",
                        "exception",
                    )
                },
            )
            assert error is None, row["exception"]
            assert (
                row["exact_output_and_descriptor_parity"]
                and row["input_unchanged"]
                and row["original_helper_restored"]
            )
            assert row["GC_restored"] and row["warning_filters_restored"] and not row["warnings"]
            assert 0 < row["process_highwater_RSS_KiB"] * 1024 <= POLICY["max_RSS_bytes"]
            if role == "R":
                if fixture.spec["operation"] is None:
                    assert row["scope"] is None, "default must retain the genuine optimized reducer"
                else:
                    scope_check(row["scope"])
                    counters = {
                        "counts": row["scope"]["counts"],
                        "fallbacks": row["scope"]["fallbacks"],
                    }
                    if scope_gold is None:
                        assert stage == "preflight"
                        scope_gold = counters
                    assert counters == scope_gold, "native reducer counts changed after preflight"
                if fixture.values is None:
                    counters = whole_check(row["gap_index"], fixture.spec)
                    if whole_gold is None:
                        assert stage == "preflight"
                        whole_gold = counters
                    assert counters == whole_gold, "compound whole counts changed after preflight"
                else:
                    assert row["gap_index"] is None
            if stage == "timed":
                sample[role].append(clocks["wall_ns"])
            del value
        assert len(rows) == 42
        result["statistics"] = statistics.summarize(sample)
        result["statistics"]["publication_qualified"] = False
        result["scope_counter_baseline"] = scope_gold
        result["whole_counter_baseline"] = whole_gold
        result["all42_exact_outputs_saved"] = True
        result["status"] = "completed_local_case_parity_and_measurement"
        result["blob_bytes"] = store.total_bytes
        result["blob_files"] = len(list(store.root.glob("*.npy")))
        check_pins(plan["source_pins"] + runtime_pins)
        if plan["kepler"] is not None:
            check_pins([plan["kepler"]])
        result["source_runtime_inputs_unchanged"] = True
        projected = (
            sum(p.stat().st_size for p in output.rglob("*") if p.is_file())
            + len(json.dumps(result, indent=2).encode())
            + 4096
        )
        assert projected <= POLICY["artifact_limit_bytes"], (
            "retain oversized artifacts; no qualification"
        )
    except Unsupported as error:
        result.update(status="unsupported", reason=str(error))
    except ImportError as error:
        result.update(
            status="unsupported", reason="runtime dependency import failed: " + str(error)
        )
    except BaseException as error:
        result.update(status="failed_or_incomplete", failure=error_record(error))
    finally:
        result["worker_elapsed_ns"] = time.monotonic_ns() - entry
        result["process_highwater_RSS_KiB"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        if result["process_highwater_RSS_KiB"] * 1024 > POLICY["max_RSS_bytes"]:
            result.update(
                status="failed_or_incomplete",
                reason="actual process RSS highwater exceeded fixed cap",
            )
        write_json(output / "result.json", result)
        event("worker_finished", status=result["status"], result=pin(output / "result.json"))
    return (
        0
        if result["status"] == "completed_local_case_parity_and_measurement"
        else 2
        if result["status"] == "unsupported"
        else 1
    )


def run_bounded(plan_path, case_root):
    import psutil

    env = dict(os.environ, PYTHONHASHSEED="0", **{key: "1" for key in THREAD_ENV})
    started, peak, violation = time.monotonic(), 0, None
    cmd = [sys.executable, "-m", "benchmarks.timeseries", "--_worker", str(plan_path)]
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
                for process in observed.values():
                    try:
                        rss += process.memory_info().rss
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
            returncode = child.wait()
            # Expected workers do not spawn children; collect/kill survivors.
            survivors = []
            for process in observed.values():
                try:
                    if process.is_running() and process.status() != psutil.STATUS_ZOMBIE:
                        survivors.append(process.pid)
                        process.kill()
                except psutil.NoSuchProcess:
                    pass
            _, alive = psutil.wait_procs(list(observed.values()), timeout=5)
    return {
        "command": cmd,
        "returncode": returncode,
        "peak_sampled_owned_RSS_bytes": peak,
        "elapsed_seconds": time.monotonic() - started,
        "resource_violation": violation,
        "survivors_at_cleanup": survivors,
        "remaining_after_cleanup": [process.pid for process in alive],
        "RSS_sampling_interval_seconds": 0.05,
        "sampled_RSS_is_not_continuous_kernel_enforcement": True,
        "no_retry": True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument(
        "--list",
        action="store_true",
        help="List the eight fixed presets without scientific imports",
    )
    selection.add_argument("--case", choices=cases.CASES)
    selection.add_argument(
        "--all", action="store_true", help="Run all eight cases serially,never concurrently"
    )
    parser.add_argument(
        "--output", type=Path, help="Fresh output directory;existing destinations are refused"
    )
    parser.add_argument(
        "--kepler",
        type=Path,
        help="Local exact official Kepler FITS;checksum and all rows/columns required",
    )
    parser.add_argument(
        "--fetch-kepler",
        action="store_true",
        help="Explicitly fetch the immutable checksum-pinned official FITS",
    )
    parser.add_argument(
        "--cpu", type=int, help="One allowed CPU;default first currently allowed CPU"
    )
    parser.add_argument("--_worker", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args._worker is not None:
        raise SystemExit(worker(args._worker))
    if args.list:
        print(json.dumps({"cases": cases.CASES, "policy": POLICY}, indent=2))
        return
    if not args.case and not args.all:
        parser.error("select --list,--case or --all")
    if args.output is None or args.output.exists():
        parser.error("--output must name a fresh directory")
    if args.kepler is not None and args.fetch_kepler:
        parser.error("choose --kepler or --fetch-kepler")
    if sys.platform != "linux" or not hasattr(os, "sched_getaffinity"):
        parser.error("bounded local runner currently requires Linux")
    allowed = os.sched_getaffinity(0)
    cpu = min(allowed) if args.cpu is None else args.cpu
    if cpu not in allowed:
        parser.error("--cpu must be allowed by current process affinity")
    try:
        import psutil  # noqa: F401
    except ImportError:
        parser.error("psutil is required;run uv sync --locked with repository dev dependencies")
    root = args.output.resolve()
    root.mkdir(parents=True)
    selected = list(cases.CASES) if args.all else [args.case]
    kepler = (
        kepler_input(args, root)
        if any(cases.CASES[name]["kind"].startswith("observed") for name in selected)
        else None
    )
    source = repo_pins()
    results = []
    for case in selected:
        case_root = root / case
        case_root.mkdir()
        if cases.CASES[case]["kind"].startswith("observed") and kepler is None:
            results.append(
                {
                    "case": case,
                    "status": "unsupported",
                    "reason": "requires --kepler exact official input or explicit "
                    "--fetch-kepler;no generated substitution",
                }
            )
            continue
        plan = {
            "schema_version": 1,
            "kind": "locally_generated_timeseries_comparison_plan_not_publication_admission",
            "case": case,
            "cpu": cpu,
            "policy": POLICY,
            "source_pins": source,
            "kepler": None if kepler is None else pin(kepler),
            "artifacts": str(case_root / "artifacts"),
        }
        # Generated cases do not inherit an irrelevant observed input identity.
        if not cases.CASES[case]["kind"].startswith("observed"):
            plan["kepler"] = None
        plan_path = case_root / "plan.json"
        write_json(plan_path, plan)
        terminal = run_bounded(plan_path, case_root)
        write_json(case_root / "terminal.json", terminal)
        path = case_root / "artifacts/result.json"
        local = (
            json.loads(path.read_text())
            if path.is_file()
            else {"status": "failed_or_incomplete", "reason": "worker did not retain a result"}
        )
        status = local["status"]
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
                "result": None if not path.is_file() else pin(path),
                "terminal": pin(case_root / "terminal.json"),
            }
        )
        if terminal["resource_violation"] == "parent_interrupted":
            break
    summary = {
        "schema_version": 1,
        "kind": "local_timeseries_comparison_summary",
        "results": results,
        "policy": POLICY,
        "serial_execution": True,
        "publication_qualified": False,
        "population_coverage_claim": False,
        "project_votes": 0,
        "private_publication_gates_unchanged": True,
    }
    write_json(root / "summary.json", summary)
    print(json.dumps(summary, indent=2))
    if any(row["status"] == "failed_or_incomplete" for row in results):
        raise SystemExit(1)
    if any(row["status"] == "unsupported" for row in results):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
