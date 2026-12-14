"""Paired extension to the ordered ZTF study. Keep the original four-way journal intact."""

import argparse
import hashlib
import json
import os
import platform
import resource
import subprocess
import sys
import time
import warnings
from contextlib import ExitStack
from pathlib import Path

from benchmarks import index_order as study
from benchmarks.index_lookup import (
    arrays,
    fingerprint,
    input_path,
    observe,
    parts,
    vector_search,
)
from benchmarks.time_objects import THREADS, require, sha

HERE = Path(__file__).resolve()
ROUNDS = ("CR", "RC", "RC", "CR", "RC", "CR")
STAGES = ("before_gather", "materialize", "file_to_ordered")
EXTRA = ("_index_scope.py", "_ephemeris.py", "_mission_epochs.py")


def code():
    return hashlib.sha256((sha(HERE) + study.code()).encode()).hexdigest()


def controls(log, cases, tiers):
    study.check(log, cases, tiers)
    return {(v["job"][0], v["job"][1]): v for v in log if v["job"][2:] == [-1, "C"]}


def schedule(refs):
    for case, tier in refs:
        for turn, order in enumerate(("CR", *ROUNDS), start=-1):
            for role in order:
                yield [case, tier, turn, role]


def worker(data, job):
    import astropy
    import numpy as np
    import pyarrow
    from astropy.table import Column, Table, index

    import rastropy as r
    import rastropy.table

    case, tier, turn, role = job
    objects, requests, n, matches = study.sizes(case, tier)
    field = study.FIELDS[case]
    require(
        len(os.sched_getaffinity(0)) == 1 and all(os.environ[k] == "1" for k in THREADS),
        "thread settings",
    )
    paths = [input_path(data, p) for p in parts(case, tier)]
    snapshot = fingerprint(paths)
    hashes = [sha(path) for path in paths]
    require(hashes == [study.base.FILES[p][1] for p in parts(case, tier)], "dataset")
    root = Path(r.__file__).resolve().parent
    package = [sha(root / name) for name in study.SOURCES]
    native = sha(rastropy._native.__file__)
    extra = [sha(root / name) for name in EXTRA]

    def hooks():
        return (
            Column.argsort,
            "argsort" in vars(Column),
            index.TableLoc._get_row_idxs_as_list,
            index.SlicedIndex.replace_rows,
        )

    before = hooks()

    def activate(stack):
        stack.enter_context(r.accelerate_index_lookup())
        stack.enter_context(r.accelerate_column_sort())
        if role == "R":
            return stack.enter_context(r.accelerate_indexed_slicing())
        return None

    # Load optional owner code outside the timer in both processes.
    r.accelerate_indexed_slicing()
    pos = np.random.default_rng(258).permutation(objects)[:requests]
    q = arrays(data, case, tier, ids_only=True)[pos]
    q.flags.writeable = False
    with warnings.catch_warnings(), ExitStack() as outer:
        warnings.simplefilter("error")
        with ExitStack() as stack:
            activate(stack)
            warm = Table(arrays(data, case, "medium"), copy=False)[:8192]
            probe = warm["objectid"].view(np.ndarray)[:128]
            warm.add_index("objectid")
            warm[warm.loc_indices[probe]]
            warm[warm.argsort(field, kind="stable")]
        del warm, probe
        counts = outer.enter_context(r.capture_dispatch()) if turn == -1 else {}
        t0 = time.perf_counter_ns()
        with ExitStack() as stack:
            owner = activate(stack)
            t = Table(arrays(data, case, tier), copy=False)
            t.add_index("objectid")
            rows = t.loc_indices[q]
            selected = t[rows]
            order = selected.argsort(field, kind="stable")
            t1 = time.perf_counter_ns()
            ordered = selected[order]
            t2 = time.perf_counter_ns()
        t3 = time.perf_counter_ns()
    require(before == hooks(), "hook restoration")
    require(len(t) == n and vector_search(t.indices[0].index.data, q) == rows, "label oracle")
    output = observe(t, selected, q, rows, matches)
    output["ordered"] = study.selection_hash(selected, order, ordered, field)
    require(fingerprint(paths) == snapshot, "file changed")
    return dict(
        job=job,
        code=code(),
        native=native,
        package=package,
        extra=extra,
        input=hashes,
        output=output,
        runtime=[
            platform.python_version(),
            np.__version__,
            astropy.__version__,
            pyarrow.__version__,
            platform.machine(),
            next(iter(os.sched_getaffinity(0))),
        ],
        routes=sorted([*key, count] for key, count in counts.items()),
        scope=owner.snapshot() if owner is not None else None,
        ns=dict(before_gather=t1 - t0, materialize=t2 - t1, file_to_ordered=t3 - t0),
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


def check(records, refs, complete=True):
    jobs = list(schedule(refs))
    require(
        0 < len(records) <= len(jobs) and (not complete or len(records) == len(jobs)),
        "schedule length",
    )
    source = code()
    for job, r in zip(jobs[: len(records)], records, strict=True):
        case, tier, turn, role = job
        ref = refs[case, tier]
        require(r["job"] == job and r["code"] == source, "job or source")
        require(
            all(r[key] == ref[key] for key in ("native", "package", "input", "runtime", "output")),
            "main study mismatch",
        )
        require(
            r["extra"] == records[0]["extra"]
            and len(r["extra"]) == len(EXTRA)
            and all(len(x) == 64 and all(c in "0123456789abcdef" for c in x) for x in r["extra"]),
            "helper sources",
        )
        require(r["routes"] == study.routes(case, turn, "C"), "dispatch")
        s = r["scope"]
        if role == "C":
            require(s is None, "unexpected relabel scope")
        else:
            count = ref["matches"]
            require(
                s is not None
                and s["installed"] is True
                and s["restored"] is True
                and s["active"] is False
                and s["fallbacks"] == {}
                and s["issues"] == []
                and s["counts"]
                == {
                    "native_attempts": 1,
                    "accepted": 1,
                    "rows": count,
                    "gather_rows": count,
                    "column_gathers": 1,
                },
                "relabel admission",
            )
        ns = r["ns"]
        require(
            set(ns) == set(STAGES)
            and all(type(v) is int and v > 0 for v in ns.values())
            and ns["before_gather"] + ns["materialize"] <= ns["file_to_ordered"],
            "timing",
        )
        require(type(r["peak_kib"]) is int and r["peak_kib"] > 0, "memory")


def run(data, output, refs, cpu):
    require(cpu in os.sched_getaffinity(0), "CPU unavailable")
    env = {**os.environ, **dict.fromkeys(THREADS, "1"), "PYTHONHASHSEED": "0"}
    records = []
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x") as journal:
        for job in schedule(refs):
            cmd = [
                "taskset",
                "-c",
                str(cpu),
                sys.executable,
                "-B",
                "-m",
                "benchmarks.index_materialize",
                "worker",
                "--data",
                str(data),
                "--job",
                json.dumps(job),
            ]
            result = subprocess.run(
                cmd, env=env, check=True, text=True, stdout=subprocess.PIPE, timeout=3600
            )
            row = json.loads(result.stdout)
            journal.write(json.dumps(row, sort_keys=True) + "\n")
            journal.flush()
            os.fsync(journal.fileno())
            records.append(row)
            check(records, refs, complete=False)
            print(*job, row["ns"]["file_to_ordered"] / 1e9, flush=True)
    check(records, refs)


def summarize(records, refs):
    import numpy as np

    check(records, refs)
    groups, weights = study.bootstrap_plan(len(ROUNDS))
    data = []
    for case, tier in refs:
        rows = [r for r in records if r["job"][:2] == [case, tier] and r["job"][2] >= 0]
        roles = [[r for r in rows if r["job"][-1] == mode] for mode in "CR"]
        for stage in STAGES:
            times = np.array([[r["ns"][stage] for r in run] for run in roles])
            med = np.median(times, axis=1)
            boot = np.median(times[:, groups], axis=2)
            data.append(
                dict(
                    case=case,
                    tier=tier,
                    stage=stage,
                    rows=refs[case, tier]["rows"],
                    median_ms=(med / 1e6).tolist(),
                    ratio=float(med[0] / med[1]),
                    ratio_ci=study.interval(boot[0] / boot[1], weights),
                    peak_kib=[max(r["peak_kib"] for r in run) for run in roles],
                )
            )
    return data


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("run", "worker", "audit"))
    p.add_argument("--data", type=Path, default=Path("benchmark-results/inputs"))
    p.add_argument("--reference", type=Path, default=Path("benchmark-results/index-order.jsonl"))
    p.add_argument("--output", type=Path, default=Path("benchmark-results/index-materialize.jsonl"))
    p.add_argument("--cases", choices=study.CASES, nargs="+", default=list(study.CASES))
    p.add_argument("--tiers", choices=study.TIERS, nargs="+", default=["medium"])
    p.add_argument("--job", help=argparse.SUPPRESS)
    args = p.parse_args()
    if args.mode == "worker":
        print(json.dumps(worker(args.data, json.loads(args.job))))
        return
    refs = controls(
        list(map(json.loads, args.reference.read_text().splitlines())), args.cases, args.tiers
    )
    if args.mode == "run":
        run(args.data, args.output, refs, next(iter(refs.values()))["runtime"][-1])
    else:
        records = list(map(json.loads, args.output.read_text().splitlines()))
        print(json.dumps(summarize(records, refs), indent=2))


if __name__ == "__main__":
    main()
