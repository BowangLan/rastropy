"""Bounded stdlib-only CPU/runtime observations for a NEW benchmark protocol.

No sampler thread, sleep, subprocess, affinity change, cache mutation, or data
selection. Filesystem snapshots belong outside primary workload clocks. Their
counters cover a wider interval and cgroups can contain unrelated processes.
"""

import argparse
import hashlib
import json
import os
import re
import resource
import time
from pathlib import Path, PurePosixPath


def unsigned(value):
    if not re.fullmatch(r"[0-9]+", value):
        raise ValueError("expected a decimal unsigned integer")
    return int(value)


def parse_cpu_stat(text):
    result = {}
    for line in text.splitlines():
        fields = line.split()
        if not fields:
            continue
        if len(fields) != 2 or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.]*", fields[0]):
            raise ValueError("invalid cpu.stat counter row")
        if fields[0] in result:
            raise ValueError("duplicate cpu.stat counter")
        result[fields[0]] = unsigned(fields[1])
    return result


def parse_cpu_max(text):
    fields = text.split()
    if len(fields) != 2:
        raise ValueError("cpu.max requires quota and period")
    quota = None if fields[0] == "max" else unsigned(fields[0])
    period = unsigned(fields[1])
    if period == 0 or quota == 0:
        raise ValueError("cpu.max quota/period must be positive")
    return {"quota_us": quota, "period_us": period}


def parse_cpu_list(text, limit=4096):
    text = text.strip()
    if not text:
        return []
    cpus = set()
    for item in text.split(","):
        fields = item.split("-")
        if len(fields) not in (1, 2):
            raise ValueError("invalid CPU range")
        start, stop = unsigned(fields[0]), unsigned(fields[-1])
        if stop < start or stop - start + 1 > limit or len(cpus) + stop - start + 1 > limit:
            raise ValueError("CPU range is reversed or exceeds observation bound")
        for cpu in range(start, stop + 1):
            if cpu in cpus:
                raise ValueError("overlapping CPU ranges")
            cpus.add(cpu)
    return sorted(cpus)


def parse_status(text):
    raw = {}
    for line in text.splitlines():
        if ":" not in line:
            raise ValueError("invalid proc status row")
        key, value = line.split(":", 1)
        if key in raw:
            raise ValueError("duplicate proc status field")
        raw[key] = value.strip()
    selected = {}
    for key in ("Threads", "voluntary_ctxt_switches", "nonvoluntary_ctxt_switches"):
        selected[key] = None if key not in raw else unsigned(raw[key])
    selected["Cpus_allowed_list"] = (
        None if "Cpus_allowed_list" not in raw else parse_cpu_list(raw["Cpus_allowed_list"])
    )
    for key in ("VmRSS", "VmHWM"):
        fields = raw.get(key, "").split()
        if not fields:
            selected[key + "_KiB"] = None
        elif len(fields) == 2 and fields[1] == "kB":
            selected[key + "_KiB"] = unsigned(fields[0])
        else:
            raise ValueError("unknown proc memory unit")
    return selected


def parse_schedstat(text):
    fields = text.split()
    if len(fields) != 3:
        raise ValueError("expected three schedstat fields")
    return dict(zip(("runtime_ns", "runqueue_wait_ns", "timeslices"), map(unsigned, fields)))


def parse_task_stat(text):
    # comm may contain spaces and parentheses. Numeric field indexes below are
    # relative to state (Linux stat field3), after the final closing parenthesis.
    pid, rest = text.split("(", 1)
    comm, tail = rest.rsplit(")", 1)
    fields = tail.split()
    if len(fields) < 37 or len(fields[0]) != 1:
        raise ValueError("short proc task stat")
    result = {"tid_or_pid": unsigned(pid.strip()), "comm": comm, "state": fields[0]}
    indexes = {
        "ppid": 1,
        "minor_faults": 7,
        "major_faults": 9,
        "user_ticks": 11,
        "system_ticks": 12,
        "threads": 17,
        "starttime_ticks": 19,
        "last_cpu_id": 36,
    }
    result.update((key, unsigned(fields[index])) for key, index in indexes.items())
    return result


def _absolute(value):
    path = PurePosixPath(value)
    if not path.is_absolute() or ".." in path.parts or "\0" in value:
        raise ValueError("unsupported cgroup namespace/path")
    return path


def _mount_unescape(value):
    return re.sub(r"\\([0-7]{3})", lambda match: chr(int(match[1], 8)), value)


def resolve_cgroup2(membership, mountinfo):
    paths = []
    for line in membership.splitlines():
        fields = line.split(":", 2)
        if len(fields) != 3:
            raise ValueError("invalid cgroup membership")
        if fields[:2] == ["0", ""]:
            paths.append(_absolute(fields[2]))
    if not paths:
        return None  # v1/unsupported is explicit, never interpreted as unthrottled.
    if len(paths) != 1:
        raise ValueError("ambiguous unified cgroup membership")
    candidates = []
    for line in mountinfo.splitlines():
        before, separator, after = line.partition(" - ")
        left, right = before.split(), after.split()
        if not separator or len(left) < 6 or not right:
            raise ValueError("invalid mountinfo row")
        if right[0] != "cgroup2":
            continue
        root, mount = _absolute(_mount_unescape(left[3])), _absolute(_mount_unescape(left[4]))
        if paths[0].is_relative_to(root):
            relative = paths[0].relative_to(root)
            candidates.append((len(root.parts), str(mount / relative), str(root), str(mount)))
    if not candidates:
        raise ValueError("cgroup/mount namespace mapping unresolved")
    candidates.sort(reverse=True)
    best = [row for row in candidates if row[0] == candidates[0][0]]
    if len({row[1] for row in best}) != 1:
        raise ValueError("ambiguous cgroup2 mount mapping")
    _, directory, root, mount = best[0]
    return {
        "membership_path": str(paths[0]),
        "mount_root": root,
        "mount_point": mount,
        "resolved_directory": directory,
    }


def file_record(path, parser=None, limit=65536):
    record = {"path": str(path)}
    try:
        with Path(path).open("rb") as stream:
            raw = stream.read(limit + 1)
        if len(raw) > limit:
            return {**record, "status": "too_large", "limit": limit}
        text = raw.decode("utf-8")
        record.update(
            status="ok", bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(), raw_text=text
        )
        if parser is not None:
            try:
                record["parsed"] = parser(text)
            except (ValueError, TypeError, IndexError) as error:
                record.update(status="parse_error", error=str(error))
    except (OSError, UnicodeError) as error:
        record.update(status="unavailable", error_type=type(error).__name__, error=str(error))
    return record


def start_clock():
    """Nested clocks; tuple-return overhead is included in the wall interval."""
    process = time.process_time_ns()
    thread = time.thread_time_ns()
    wall = time.perf_counter_ns()
    return process, thread, wall


def stop_clock(begin):
    """Wall ends first; CPU brackets are slightly wider and are diagnostics."""
    wall = time.perf_counter_ns()
    thread = time.thread_time_ns()
    process = time.process_time_ns()
    return {
        "wall_begin_ns": begin[2],
        "wall_end_ns": wall,
        "wall_ns": wall - begin[2],
        "process_begin_ns": begin[0],
        "process_end_ns": process,
        "process_cpu_ns": process - begin[0],
        "thread_begin_ns": begin[1],
        "thread_end_ns": thread,
        "thread_cpu_ns": thread - begin[1],
        "CPU_brackets_include_clock_call_overhead": True,
        "no_overhead_subtraction": True,
    }


def counter_delta(before, after):
    """Compare observed integers; the caller must first bind task/cgroup identity."""
    if type(before) is not dict or type(after) is not dict or set(before) != set(after):
        return {"status": "field_set_changed"}
    if not before:
        return {"status": "no_observed_counters"}
    if any(type(v) is not int or v < 0 for v in [*before.values(), *after.values()]):
        return {"status": "unsupported_counter_type"}
    differences = {key: after[key] - value for key, value in before.items()}
    if any(value < 0 for value in differences.values()):
        return {"status": "counter_reset_or_identity_changed", "raw_differences": differences}
    return {"status": "monotone", "deltas": differences}


def _usage(who):
    value = resource.getrusage(who)
    return {
        key: getattr(value, key)
        for key in ("ru_nvcsw", "ru_nivcsw", "ru_minflt", "ru_majflt", "ru_maxrss")
    }


def snapshot():
    """A bounded Linux observation outside workload clocks, not a timing verdict."""
    start_wall, start_cpu = time.perf_counter_ns(), time.process_time_ns()
    result = {
        "schema": 1,
        "pid": os.getpid(),
        "observer_begin_wall_ns": start_wall,
        "clock_ticks_per_second": os.sysconf("SC_CLK_TCK"),
        "rusage_process": _usage(resource.RUSAGE_SELF),
        "rusage_thread": _usage(resource.RUSAGE_THREAD),
        "ru_maxrss_unit": "KiB_on_Linux",
        "cgroup_counters_are_not_owned_process_counters": True,
    }
    result["clock_info"] = {
        name: vars(time.get_clock_info(name))
        for name in ("perf_counter", "process_time", "thread_time")
    }
    affinity = sorted(os.sched_getaffinity(0))
    result["CPU_affinity"] = affinity
    result["thread_status"] = file_record("/proc/thread-self/status", parse_status)
    result["thread_stat"] = file_record("/proc/thread-self/stat", parse_task_stat)
    result["parent_stat"] = file_record(f"/proc/{os.getppid()}/stat", parse_task_stat)
    result["thread_schedstat"] = file_record("/proc/thread-self/schedstat", parse_schedstat)
    membership = file_record("/proc/self/cgroup")
    mounts = file_record("/proc/self/mountinfo", limit=256 * 1024)
    result["cgroup_membership"], result["mountinfo"] = membership, mounts
    result["cgroup2"] = {"status": "unavailable", "ancestors": []}
    if membership["status"] == mounts["status"] == "ok":
        try:
            resolved = resolve_cgroup2(membership["raw_text"], mounts["raw_text"])
            if resolved is None:
                result["cgroup2"]["status"] = "unsupported_v1_or_no_unified_membership"
            else:
                current, stop = Path(resolved["resolved_directory"]), Path(resolved["mount_point"])
                ancestors = []
                for _ in range(32):
                    ancestors.append(
                        {
                            "directory": str(current),
                            "cpu_stat": file_record(current / "cpu.stat", parse_cpu_stat),
                            "cpu_max": file_record(current / "cpu.max", parse_cpu_max),
                        }
                    )
                    if current == stop:
                        break
                    current = current.parent
                result["cgroup2"] = {
                    "status": "resolved",
                    **resolved,
                    "ancestors": ancestors,
                    "ancestor_chain_complete": ancestors[-1]["directory"] == str(stop),
                    "effective_cpus": file_record(
                        Path(resolved["resolved_directory"]) / "cpuset.cpus.effective",
                        parse_cpu_list,
                    ),
                }
        except ValueError as error:
            result["cgroup2"].update(status="namespace_mapping_unresolved", error=str(error))
    result["frequency"] = []
    for cpu in affinity[:64]:
        directory = Path(f"/sys/devices/system/cpu/cpu{cpu}/cpufreq")
        result["frequency"].append(
            {
                "cpu": cpu,
                "frequency_unit": "kHz_reported_by_cpufreq",
                "files": {
                    name: file_record(directory / name)
                    for name in (
                        "scaling_cur_freq",
                        "cpuinfo_cur_freq",
                        "scaling_min_freq",
                        "scaling_max_freq",
                        "scaling_governor",
                        "scaling_driver",
                    )
                },
            }
        )
    result["frequency_CPU_limit"], result["frequency_omitted_CPUs"] = 64, affinity[64:]
    result["observer_process_cpu_ns"] = time.process_time_ns() - start_cpu
    result["observer_end_wall_ns"] = time.perf_counter_ns()
    result["observer_wall_ns"] = result["observer_end_wall_ns"] - start_wall
    result["limits"] = [
        "file snapshots span a wider interval than workload clocks",
        "CPU frequency may be absent, virtualized, stale or sampled",
        "cgroup activity can include unrelated processes and inaccessible ancestors",
        "schedstat may be disabled or zero; no causal diagnosis follows from absence",
        "telemetry itself perturbs runtime state and is never subtracted or used to select samples",
    ]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not args.capture:
        print(json.dumps({"status": "prepared_only_no_runtime_snapshot"}))
        return
    if args.output is None or args.output.exists():
        raise ValueError("explicit fresh observation output required")
    args.output.write_text(json.dumps(snapshot(), indent=2, sort_keys=True, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
