"""Optional full-Lightkurve benchmarks: python -m benchmarks.lightkurve.

Two fixed observed unfolded recipes; complete preflight, matched imports,
12 balanced A1/A2/R rounds,42 exact outputs and no publication qualification.
Lightkurve is optional and is imported only inside a bounded child process.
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

from .lightkurve_support import observer, protocol
from .timeseries import (
    THREAD_ENV,
    Unsupported,
    check_pins,
    error_record,
    kepler_input,
    pin,
    repo_pins,
    write_json,
)
from .timeseries_support import runtime_observation, snapshot, statistics

REPO = Path(__file__).resolve().parents[1]
POLICY = protocol.POLICY


def source_selection(checkout):
    """Pin an explicit checkout without importing candidate/scientific code."""
    if checkout is None:
        return None
    root = Path(checkout).expanduser().resolve(strict=True)
    src = (root / "src").resolve(strict=True)
    package = (src / "rastropy").resolve(strict=True)
    if not (
        src.is_relative_to(root)
        and package.is_relative_to(src)
        and (package / "__init__.py").is_file()
    ):
        raise ValueError("--source-root must contain src/rastropy/__init__.py")
    paths = {
        path.resolve()
        for path in package.rglob("*")
        if path.is_file() and (path.suffix == ".py" or path.name.endswith((".so", ".pyd")))
    }
    if any(not path.is_relative_to(package) for path in paths):
        raise ValueError("candidate files escape the selected source package")
    if not any(
        path.name.startswith("_native.") and path.suffix in (".so", ".pyd") for path in paths
    ):
        raise ValueError(
            "--source-root requires its built release native extension in src/rastropy"
        )
    paths.update(
        root / name
        for name in ("pyproject.toml", "uv.lock", "Cargo.toml", "Cargo.lock", "build.rs")
        if (root / name).is_file()
    )
    return {
        "root": str(root),
        "src": str(src),
        "package": str(package),
        "pins": [pin(path) for path in sorted(paths)],
    }


def check_candidate_origins(modules, selection):
    if selection is None:
        return
    package = Path(selection["package"])
    expected = {Path(row["path"]).resolve() for row in selection["pins"]}
    for key, name in protocol.MODULE_NAMES.items():
        if name == "rastropy" or name.startswith("rastropy."):
            path = Path(modules[key].__file__).resolve()
            if not path.is_relative_to(package) or path not in expected:
                raise Unsupported("candidate module outside explicit pinned source: " + name)


def canonical(module, qualname, source):
    function = module
    for part in qualname.split("."):
        function = getattr(function, part)
    function = inspect.unwrap(function)
    if type(function) is types.MethodType:
        function = function.__func__
    assert type(function) is types.FunctionType and function.__globals__ is vars(module)
    filename = str(Path(source["path"]).resolve())
    assert str(Path(function.__code__.co_filename).resolve()) == filename
    matches = []

    def visit(code):
        if (code.co_qualname, code.co_firstlineno) == (
            function.__qualname__,
            function.__code__.co_firstlineno,
        ):
            matches.append(code)
        for value in code.co_consts:
            if type(value) is types.CodeType:
                visit(value)

    visit(compile(Path(filename).read_bytes(), filename, "exec", dont_inherit=True))
    assert len(matches) == 1 and matches[0] == function.__code__
    return {
        "module": module.__name__,
        "qualname": qualname,
        "source": source,
        "live_code_equals_pinned_source": True,
    }


def worker(plan_path):
    plan = json.loads(plan_path.read_text())
    assert plan["policy"] == POLICY and plan["case"] in protocol.CASES
    output = Path(plan["artifacts"])
    output.mkdir()
    entry = time.monotonic_ns()
    rows, samples = [], {role: [] for role in statistics.ROLES}
    cpu_samples = {
        key: {role: [] for role in statistics.ROLES} for key in ("process_cpu_ns", "thread_cpu_ns")
    }
    result = {
        "schema_version": 1,
        "kind": "local_fixed_Lightkurve_comparison",
        "status": "started",
        "case": plan["case"],
        "fixture": protocol.CASES[plan["case"]],
        "boundary": "observed_full_unfolded_Lightkurve_bin_operator",
        "policy": POLICY,
        "plan": pin(plan_path),
        "calls": rows,
        "schedule": statistics.schedule(),
        "publication_qualified": False,
        "population_coverage_claim": False,
        "project_votes": 0,
        "full_state_equivalence_proven": False,
        "read_inside_clock": False,
        "R_scope_constructor_entry_exit_inside_clock": True,
        "limitations": [
            "case-specific empirical exact parity only",
            "live classes, masks, ownership, units, aliases, warnings "
            "and native counters are producer observations",
            "FENV/errno, allocation/GC/refcounts, traps/signals/reflection "
            "and full hidden state unresolved",
            "telemetry remains outside clocks and never filters or corrects samples",
            "local results are not separately admitted publication or population coverage evidence",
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
    store = None
    try:
        if sys.flags.optimize or os.environ.get("PYTHONOPTIMIZE") not in (None, "0"):
            raise Unsupported("unoptimized Python required")
        os.sched_setaffinity(0, {plan["cpu"]})
        assert os.sched_getaffinity(0) == {plan["cpu"]}
        assert all(os.environ.get(name) == "1" for name in THREAD_ENV)
        check_pins(plan["source_pins"] + [plan["kepler"]])
        assert plan["kepler"]["sha256"] == protocol.KEPLER_SHA
        with warnings.catch_warnings(record=True) as preparation_warnings:
            import lightkurve as lk
            import numpy as np
            from astropy import units as u
            from astropy.table.index import SlicedIndex
            from astropy.timeseries import downsample
            from lightkurve import lightcurve as lightcurve_module

            original = downsample.aggregate_downsample
            original_code = original.__code__
            original_bin = lightcurve_module.LightCurve.bin
            original_bin_code = inspect.unwrap(original_bin).__code__
            original_index = vars(SlicedIndex)["replace_rows"]
            bindings = {
                key: vars(downsample)[key]
                for key in (
                    "aggregate_downsample",
                    "reduceat",
                    "nanmean_reduceat",
                    "_to_relative_longdouble",
                )
            }
            # Bind genuine originals before choosing the explicit candidate path.
            # No PYTHONPATH, .pth mutation or installed rastropy metadata is needed.
            selection = plan["candidate_source"]
            if os.environ.get("PYTHONPATH") not in (None, ""):
                raise Unsupported("worker requires empty PYTHONPATH")
            if selection is not None:
                check_pins(selection["pins"])
                if any(name == "rastropy" or name.startswith("rastropy.") for name in sys.modules):
                    raise Unsupported("candidate was imported before explicit source selection")
                sys.path.insert(0, selection["src"])
            # Same import/preparation for A1/A2/R; no owner before the R clock.
            importlib.import_module("rastropy.timeseries")
            modules = {
                key: importlib.import_module(name) for key, name in protocol.MODULE_NAMES.items()
            }
            check_candidate_origins(modules, selection)
            factory = modules["package"].accelerate_binning_pipeline
        result["candidate_import"] = {
            "mode": "explicit_pinned_source_checkout"
            if selection is not None
            else "default_python_path",
            "selection": selection,
            "PYTHONPATH_actual": os.environ.get("PYTHONPATH"),
            "rastropy_distribution_metadata_required": False,
        }
        result["preparation_warnings"] = warning_rows(preparation_warnings)
        versions = {key: importlib.metadata.version(key) for key in protocol.VERSIONS}
        if versions != protocol.VERSIONS:
            raise Unsupported("fixed released recipe requires versions " + str(protocol.VERSIONS))
        result["versions"] = versions
        origins = {key: pin(module.__file__) for key, module in modules.items()}
        for key, digest in protocol.RELEASED_SHA.items():
            if origins[key]["sha256"] != digest:
                raise Unsupported("released Lightkurve source differs: " + key)
        result["actual_origins"] = origins
        native = modules["native"]
        for name in protocol.NATIVE_FUNCTIONS:
            function = getattr(native, name, None)
            if not (
                type(function) is types.BuiltinFunctionType
                and function.__self__ is native
                and function.__name__ == name
                and function.__module__ == "rastropy._native"
            ):
                raise Unsupported("actual native builtin missing: " + name)
        result["native_builtin_identities_observed"] = list(protocol.NATIVE_FUNCTIONS)
        build = native.build_info()
        if (
            build.get("profile") != "release"
            or build.get("debug_assertions")
            or build.get("opt_level") != "3"
        ):
            raise Unsupported("release native extension required")
        result["native_build"] = build
        result["canonical_functions"] = [
            canonical(modules[key], name, origins[key])
            for key, names in protocol.FUNCTION_CHECKS.items()
            for name in names
        ]
        assert lightcurve_module.aggregate_downsample is original
        assert lightcurve_module.rmse.reduceat is lightcurve_module.rmse_reduceat
        assert lightcurve_module.nanstd.reduceat is lightcurve_module.nanstd_reduceat
        with warnings.catch_warnings(record=True) as read_warnings:
            curve = lk.read(plan["kepler"]["path"])
        result["read_warnings"] = warning_rows(read_warnings)
        assert type(curve) is lk.KeplerLightCurve and curve.colnames == protocol.INPUT_COLUMNS
        assert len(curve) == 14242 and curve.time.format == "bkjd" and curve.time.scale == "tdb"
        assert (
            snapshot.payload_sha(np, np.asarray(curve.meta["QUALITY_MASK"]))
            == protocol.QUALITY_MASK_SHA
        )
        bound_bin = curve.bin
        store = snapshot.BlobStore(output / "blobs", np, POLICY["blob_limit_bytes"])
        inputs = observer.Snapshot(store).lightcurve(curve)
        write_json(output / "inputs.json", inputs)
        input_signature = snapshot.signature(inputs)
        support_sources = {
            "statistics": pin(statistics.__file__),
            "snapshot": pin(snapshot.__file__),
            "runtime_observation": pin(runtime_observation.__file__),
            "observer": pin(observer.__file__),
            "protocol": pin(protocol.__file__),
        }
        assert support_sources["statistics"]["sha256"] == protocol.STATISTICS_SHA
        assert support_sources["snapshot"]["sha256"] == protocol.BASE_OBSERVER_SHA
        assert support_sources["runtime_observation"]["sha256"] == protocol.RUNTIME_OBSERVATION_SHA
        result["support_sources"] = support_sources
        runtime_paths = {
            Path(module.__file__).resolve()
            for module in list(sys.modules.values())
            if getattr(module, "__file__", None) and Path(module.__file__).is_file()
        }
        runtime_pins = [pin(path) for path in sorted(runtime_paths)]
        write_json(output / "runtime-files.json", runtime_pins)
        if not gc.isenabled():
            raise Unsupported("enabled entry GC required")
        gc.collect()
        rss = next(
            int(line.split()[1]) * 1024
            for line in Path("/proc/self/status").read_text().splitlines()
            if line.startswith("VmRSS:")
        )
        estimate = rss + protocol.EXTRA_LIVE_ESTIMATE_BYTES
        result["resource_preflight"] = {
            "current_RSS_bytes": rss,
            "estimated_live_bytes": estimate,
            "planning_estimate_is_not_upper_bound": True,
            "hard_controller_cap_required": True,
        }
        if estimate > POLICY["max_RSS_bytes"]:
            raise Unsupported("fixed384MiB preflight refusal; no trimming or retry")
        gold, baseline = None, None
        for stage, round_number, position, role in statistics.schedule():
            if time.monotonic_ns() - entry >= POLICY["new_call_deadline_seconds"] * 10**9:
                raise RuntimeError("new-call deadline exceeded; no retry")
            assert all(vars(downsample)[key] is value for key, value in bindings.items())
            assert original.__code__ is original_code and modules["pipeline"]._ACTIVE is None
            assert (
                modules["index_scope"]._ACTIVE is None
                and modules["reduction_scope"]._ACTIVE is None
            )
            check_pins(plan["source_pins"] + runtime_pins + [plan["kepler"]])
            ident = len(rows)
            before_input = observer.Snapshot(store).lightcurve(curve)
            before_path = output / f"input-before-{ident:02}.json"
            write_json(before_path, before_input)
            assert snapshot.signature(before_input) == input_signature
            event(
                "call_started",
                call_id=ident,
                stage=stage,
                round=round_number,
                position=position,
                role=role,
            )
            gc_before = gc.isenabled()
            assert gc_before
            collected = gc.collect()
            state, value, error = {"owner": None}, None, None
            filters_before = list(warnings.filters)
            with warnings.catch_warnings(record=True) as caught:
                gc.disable()
                before = runtime_observation.snapshot()
                begin = runtime_observation.start_clock()
                try:
                    if role == "R":
                        value = protocol.candidate(bound_bin, plan["case"], u, factory, state)
                    else:
                        value = protocol.invoke(bound_bin, plan["case"], u)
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
                "GC_enabled_before": gc_before,
                "GC_collected_before_clock": collected,
                "GC_disabled_during_clock": True,
                "GC_restored": gc.isenabled(),
                "warning_filters_restored": warnings.filters == filters_before,
                "warnings": warning_rows(caught),
                "pipeline": None if state["owner"] is None else state["owner"].snapshot(),
                "exception": None if error is None else error_record(error),
                "input_before_manifest": pin(before_path),
            }
            rows.append(row)
            after_input = observer.Snapshot(store).lightcurve(curve)
            after_path = output / f"input-after-{ident:02}.json"
            write_json(after_path, after_input)
            row["input_after_manifest"] = pin(after_path)
            row["input_unchanged"] = snapshot.signature(after_input) == input_signature
            row["original_helper_restored"] = (
                original.__code__ is original_code
                and lightcurve_module.aggregate_downsample is original
                and lightcurve_module.LightCurve.bin is original_bin
                and inspect.unwrap(original_bin).__code__ is original_bin_code
                and vars(SlicedIndex)["replace_rows"] is original_index
                and modules["pipeline"]._ACTIVE is None
                and modules["index_scope"]._ACTIVE is None
                and modules["reduction_scope"]._ACTIVE is None
                and all(vars(downsample)[key] is value for key, value in bindings.items())
            )
            if value is not None:
                observed = observer.Snapshot(store).lightcurve(value)
                manifest = output / f"output-{ident:02}.json"
                write_json(manifest, observed)
                row["output_manifest"] = pin(manifest)
                assert (
                    type(value) is type(curve)
                    and len(value) == protocol.CASES[plan["case"]]["output_rows"]
                )
                assert value.colnames == protocol.OUTPUT_COLUMNS
                exact = {"output": snapshot.signature(observed), "warnings": row["warnings"]}
                if gold is None:
                    assert (stage, role) == ("preflight", "A1")
                    gold = exact
                row["exact_output_and_descriptor_parity"] = exact == gold
            row["process_highwater_RSS_KiB"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            write_json(output / f"call-{ident:02}.json", row)
            event(
                "call_completed",
                call_id=ident,
                stage=stage,
                role=role,
                clocks=clocks,
                exception=row["exception"],
            )
            assert error is None, row["exception"]
            assert (
                row["input_unchanged"]
                and row["original_helper_restored"]
                and row["exact_output_and_descriptor_parity"]
            )
            assert row["GC_restored"] and row["warning_filters_restored"] and row["warnings"] == []
            assert 0 < row["process_highwater_RSS_KiB"] * 1024 <= POLICY["max_RSS_bytes"]
            if role == "R":
                try:
                    counters = protocol.counter_baseline(row["pipeline"], plan["case"])
                except (AssertionError, KeyError, TypeError) as exc:
                    raise Unsupported(
                        "actual pipeline did not accept the complete two-call/four-index route"
                    ) from exc
                if baseline is None:
                    assert stage == "preflight"
                    baseline = counters
                assert counters == baseline, "actual native counters changed after preflight"
            else:
                assert row["pipeline"] is None
            if stage == "timed":
                samples[role].append(clocks["wall_ns"])
                for key in cpu_samples:
                    cpu_samples[key][role].append(clocks[key])
            del value
        assert len(rows) == 42
        result.update(
            statistics=statistics.summarize(samples),
            CPU_diagnostic_statistics={
                key: statistics.summarize(values) for key, values in cpu_samples.items()
            },
            pipeline_counter_baseline=baseline,
            all42_exact_outputs_saved=True,
            status="completed_local_case_parity_and_measurement",
        )
        result["statistics"]["publication_qualified"] = False
        check_pins(plan["source_pins"] + runtime_pins + [plan["kepler"]])
        result["source_runtime_inputs_unchanged"] = True
    except (Unsupported, ImportError) as error:
        result.update(status="unsupported", reason=str(error))
    except BaseException as error:
        result.update(status="failed_or_incomplete", failure=error_record(error))
    finally:
        if store is not None:
            result.update(
                blob_bytes=store.total_bytes, blob_files=len(list(store.root.glob("*.npy")))
            )
        result["worker_elapsed_ns"] = time.monotonic_ns() - entry
        result["process_highwater_RSS_KiB"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        if result["process_highwater_RSS_KiB"] * 1024 > POLICY["max_RSS_bytes"]:
            result.update(status="failed_or_incomplete", reason="RSS highwater exceeded cap")
        projected = (
            sum(p.stat().st_size for p in output.rglob("*") if p.is_file())
            + len(json.dumps(result).encode())
            + 4096
        )
        if projected > POLICY["artifact_limit_bytes"]:
            result.update(
                status="failed_or_incomplete", reason="artifact cap exceeded; all bytes retained"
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


def warning_rows(caught):
    return [
        {
            "class": w.category.__module__ + "." + w.category.__qualname__,
            "message": str(w.message),
            "filename": w.filename,
            "lineno": w.lineno,
        }
        for w in caught
    ]


def run_bounded(plan_path, case_root):
    import psutil

    env = dict(os.environ, PYTHONPATH="", PYTHONHASHSEED="0", **{key: "1" for key in THREAD_ENV})
    started, peak, violation = time.monotonic(), 0, None
    cmd = [sys.executable, "-m", "benchmarks.lightkurve", "--_worker", str(plan_path)]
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
    selected = parser.add_mutually_exclusive_group(required=False)
    selected.add_argument(
        "--list", action="store_true", help="List two cases without scientific imports"
    )
    selected.add_argument("--case", choices=protocol.CASES)
    selected.add_argument("--all", action="store_true", help="Run the two fixed cases serially")
    parser.add_argument("--output", type=Path, help="Fresh directory only")
    parser.add_argument("--kepler", type=Path, help="Exact unchanged official Kepler FITS")
    parser.add_argument(
        "--fetch-kepler", action="store_true", help="Explicit checksum-pinned bounded download"
    )
    parser.add_argument("--cpu", type=int, help="One allowed CPU,first allowed by default")
    parser.add_argument(
        "--source-root",
        type=Path,
        help="Explicit checkout containing src/rastropy and its release native extension; "
        "no installation needed",
    )
    parser.add_argument("--_worker", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args._worker is not None:
        raise SystemExit(worker(args._worker))
    if args.list:
        print(
            json.dumps(
                {"cases": protocol.CASES, "boundary": protocol.CASE_KIND, "policy": POLICY},
                indent=2,
            )
        )
        return
    if not args.case and not args.all:
        parser.error("select --list,--case or --all")
    if args.output is None or args.output.exists():
        parser.error("--output must name a fresh directory")
    if args.kepler is not None and args.fetch_kepler:
        parser.error("choose --kepler or --fetch-kepler")
    if sys.platform != "linux" or not hasattr(os, "sched_getaffinity"):
        parser.error("bounded runner requires Linux")
    try:
        import psutil
    except ImportError:
        parser.error("psutil dev dependency required")
    allowed = os.sched_getaffinity(0)
    cpu = min(allowed) if args.cpu is None else args.cpu
    if cpu not in allowed:
        parser.error("--cpu must be allowed")
    try:
        candidate_source = source_selection(args.source_root)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    root = args.output.resolve()
    root.mkdir(parents=True)
    kepler = kepler_input(args, root)
    source = repo_pins()
    if candidate_source is not None:
        by_path = {row["path"]: row for row in source + candidate_source["pins"]}
        source = [by_path[path] for path in sorted(by_path)]
    results = []
    for case in list(protocol.CASES) if args.all else [args.case]:
        case_root = root / case
        case_root.mkdir()
        if kepler is None:
            results.append(
                {
                    "case": case,
                    "status": "unsupported",
                    "reason": "exact observed --kepler or explicit --fetch-kepler required; "
                    "no generated substitute",
                }
            )
            continue
        available = psutil.virtual_memory().available
        if available < POLICY["max_RSS_bytes"] + POLICY["reserve_bytes"]:
            results.append(
                {
                    "case": case,
                    "status": "unsupported",
                    "reason": "384MiB+512MiB entry headroom unavailable",
                    "available_bytes_at_entry": available,
                }
            )
            continue
        plan = {
            "schema_version": 1,
            "kind": "local_Lightkurve_comparison_plan_not_publication_admission",
            "case": case,
            "cpu": cpu,
            "policy": POLICY,
            "source_pins": source,
            "candidate_source": candidate_source,
            "kepler": pin(kepler),
            "artifacts": str(case_root / "artifacts"),
            "available_bytes_at_entry": available,
        }
        path = case_root / "plan.json"
        write_json(path, plan)
        terminal = run_bounded(path, case_root)
        write_json(case_root / "terminal.json", terminal)
        result_path = case_root / "artifacts/result.json"
        local = (
            json.loads(result_path.read_text())
            if result_path.is_file()
            else {"status": "failed_or_incomplete"}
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
                "result": pin(result_path) if result_path.is_file() else None,
                "terminal": pin(case_root / "terminal.json"),
            }
        )
        if terminal["resource_violation"] == "parent_interrupted":
            break
    summary = {
        "schema_version": 1,
        "kind": "local_Lightkurve_comparison_summary",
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
