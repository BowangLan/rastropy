"""ZTF index construction, selection and ordering in four balanced processes per round."""

import argparse
import hashlib
import itertools
import json
import math
import os
import platform
import re
import resource
import subprocess
import sys
import time
import warnings
from contextlib import ExitStack
from pathlib import Path

from benchmarks import index_lookup as base
from benchmarks.time_objects import THREADS, require, sha

HERE = Path(__file__).resolve()
TIERS = base.TIERS[1:]
CASES = tuple(base.SIZES)
ROLES = "ABLC"
# Williams square for the two stock processes, lookup only and both scopes.
# The second square swaps A and B while preserving position and carryover balance.
ROUNDS = ("ABCL", "BLAC", "LCBA", "CALB", "BACL", "ALBC", "LCAB", "CBLA")
STAGES = (
    "read",
    "build",
    "lookup",
    "gather",
    "selection",
    "file_to_selected",
    "order",
    "materialize",
    "file_to_ordered",
)
PRIMARY = "file_to_ordered"
FIELDS = {"catalog": "objra", "visits": "hmjd"}
SOURCES = ("__init__.py", "_config.py", "table/__init__.py", "table/_order.py", "table/_lookup.py")


def code():
    return hashlib.sha256((sha(HERE) + base.runner_id()).encode()).hexdigest()


def sizes(case, tier):
    return base.SIZES[case][base.TIERS.index(tier)]


def schedule(cases, tiers):
    for tier, case in itertools.product(tiers, cases):
        for turn, order in enumerate(("ALC", *ROUNDS), start=-1):
            for role in order:
                yield [case, tier, turn, role]


def selection_hash(selected, order, ordered, field):
    import numpy as np
    from astropy.table import Column, Table

    require(
        type(order) is Column
        and order.dtype == np.intp
        and order.base is None
        and order.flags.owndata
        and order.flags.writeable
        and order.name == field
        and order.parent_table is None
        and not order.indices,
        "permutation ownership",
    )
    oracle = np.argsort(np.asarray(selected[field]), kind="stable")
    require(np.array_equal(order, oracle), "unstable ordering")
    require(
        type(ordered) is Table
        and ordered.primary_key == ("objectid",)
        and ordered.colnames == selected.colnames
        and ordered.meta == selected.meta
        and len(ordered.indices) == 1
        and ordered.indices[0].original,
        "ordered table",
    )
    index = ordered.indices[0].index.data
    for name in selected.colnames:
        require(not np.shares_memory(selected[name], ordered[name]), "aliased ordered result")
        require(
            base.digest(np.asarray(selected[name])[oracle]) == base.digest(ordered[name]),
            "ordered payload",
        )
    state = []
    for value in (order, *ordered.columns.values(), index.cols[0], index.row_index):
        state.append(
            [
                type(value).__name__,
                base.digest(value),
                value.flags.num,
                value.dtype.str,
                value.shape,
                value.strides,
            ]
        )
    return hashlib.sha256(json.dumps(state).encode()).hexdigest()


def worker(folder, job):
    import astropy
    import numpy as np
    import pyarrow
    from astropy.table import Column, Table, index

    case, tier, turn, role = job
    objects, requests, n, matches = sizes(case, tier)
    require(
        len(os.sched_getaffinity(0)) == 1 and all(os.environ[k] == "1" for k in THREADS),
        "thread controls",
    )
    require("rastropy" not in sys.modules, "preloaded candidate")
    files = [base.input_path(folder, p) for p in base.parts(case, tier)]
    snapshot = base.fingerprint(files)
    hashes = [sha(path) for path in files]
    require(hashes == [base.FILES[p][1] for p in base.parts(case, tier)], "dataset")

    def hooks():
        return Column.argsort, "argsort" in vars(Column), index.TableLoc._get_row_idxs_as_list

    saved = hooks()
    if role in ("L", "C"):
        import rastropy as r
        import rastropy.table

        root = Path(r.__file__).resolve().parent
        native = sha(rastropy._native.__file__)
        package = [sha(root / name) for name in SOURCES]
    else:
        r = native = package = None

    def activate(stack):
        if r:
            stack.enter_context(r.accelerate_index_lookup())
            if role == "C":
                stack.enter_context(r.accelerate_column_sort())

    field = FIELDS[case]
    pos = np.random.default_rng(258).permutation(objects)[:requests]
    q = base.arrays(folder, case, tier, ids_only=True)[pos]
    q.flags.writeable = False
    with warnings.catch_warnings(), ExitStack() as outer:
        warnings.simplefilter("error")
        # Warm all roles on the same small batch. The first ID lookup with
        # 4096 or more rows also warms both routes of the candidate sort.
        with ExitStack() as stack:
            activate(stack)
            warm = Table(base.arrays(folder, case, "medium"), copy=False)[:8192]
            probe = warm["objectid"].view(np.ndarray)[:128]
            warm.add_index("objectid")
            warm[warm.loc_indices[probe]]
            warm.argsort(field, kind="stable")
        del warm, probe
        counts = outer.enter_context(r.capture_dispatch()) if r and turn == -1 else {}
        cpu0 = time.process_time_ns()
        t0 = time.perf_counter_ns()
        with ExitStack() as stack:
            activate(stack)
            t = Table(base.arrays(folder, case, tier), copy=False)
            t1 = time.perf_counter_ns()
            t.add_index("objectid")
            t2 = time.perf_counter_ns()
            rows = t.loc_indices[q]
            t3 = time.perf_counter_ns()
            selected = t[rows]
            t4 = time.perf_counter_ns()
            order = selected.argsort(field, kind="stable")
            t5 = time.perf_counter_ns()
            ordered = selected[order]
            t6 = time.perf_counter_ns()
        t7 = time.perf_counter_ns()
        cpu = time.process_time_ns() - cpu0
    require(saved == hooks(), "hook restoration")
    require(r is not None or "rastropy" not in sys.modules, "stock contamination")
    require(len(t) == n and base.vector_search(t.indices[0].index.data, q) == rows, "label oracle")
    output = base.observe(t, selected, q, rows, matches)
    output["ordered"] = selection_hash(selected, order, ordered, field)
    require(snapshot == base.fingerprint(files), "dataset changed")
    return dict(
        job=job,
        rows=n,
        matches=matches,
        requests=requests,
        input=hashes,
        runtime=[
            platform.python_version(),
            np.__version__,
            astropy.__version__,
            pyarrow.__version__,
            platform.machine(),
            next(iter(os.sched_getaffinity(0))),
        ],
        code=code(),
        native=native,
        package=package,
        output=output,
        routes=sorted([*key, count] for key, count in counts.items()),
        ns=dict(
            zip(
                STAGES,
                [t1 - t0, t2 - t1, t3 - t2, t4 - t3, t4 - t2, t4 - t0, t5 - t4, t6 - t5, t7 - t0],
                strict=True,
            )
        ),
        cpu_ns=cpu,
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


def routes(case, turn, role):
    if turn != -1 or role in "AB":
        return []
    events = [["table.index_lookup", "rust", "1", 1]]
    if role == "C":
        events.append(["column.argsort", "rust", "radix", 3 if case == "catalog" else 1])
        if case == "visits":
            events.append(["column.argsort", "rust", "runs", 2])
    return sorted(events)


def check(records, cases, tiers, complete=True):
    def valid(value):
        return type(value) is str and re.fullmatch("[0-9a-f]{64}", value)

    for subset, domain in ((cases, CASES), (tiers, TIERS)):
        require(
            subset and len(set(subset)) == len(subset) and set(subset) <= set(domain),
            "cases or tiers",
        )
    jobs = list(schedule(cases, tiers))
    require(
        0 < len(records) <= len(jobs) and (not complete or len(records) == len(jobs)),
        "incomplete schedule",
    )
    runner = code()
    anchors = {}
    candidate = None
    for job, row in zip(jobs[: len(records)], records, strict=True):
        case, tier, turn, role = job
        require(row["job"] == job and row["code"] == runner, "job or source")
        require(row["runtime"] == records[0]["runtime"] and len(row["runtime"]) == 6, "runtime")
        require(row["input"] == [base.FILES[p][1] for p in base.parts(case, tier)], "input")
        require(
            (row["requests"], row["rows"], row["matches"]) == sizes(case, tier)[1:], "dimensions"
        )
        binary = row["native"], row["package"]
        if role in "LC":
            if candidate is None:
                candidate = binary
            require(
                binary == candidate
                and valid(binary[0])
                and type(binary[1]) is list
                and len(binary[1]) == len(SOURCES)
                and all(map(valid, binary[1])),
                "binary or package",
            )
        else:
            require(binary == (None, None), "stock")
        require(row["routes"] == routes(case, turn, role), "dispatch")
        output = row["output"]
        require(
            set(output) == {"request", "labels", "state", "ordered"}
            and all(map(valid, output.values())),
            "digests",
        )
        require(output == anchors.setdefault((case, tier), output), "divergent output")
        ns = row["ns"]
        require(
            set(ns) == set(STAGES)
            and all(type(n) is int and n > 0 for n in ns.values())
            and ns["lookup"] + ns["gather"] == ns["selection"]
            and ns["read"] + ns["build"] + ns["selection"] == ns["file_to_selected"]
            and ns["file_to_selected"] + ns["order"] + ns["materialize"] <= ns[PRIMARY],
            "timing",
        )
        require(
            all(type(row[k]) is int and row[k] > 0 for k in ("cpu_ns", "peak_kib")), "resources"
        )


def run(folder, output, cases, tiers, cpu):
    require(cpu in os.sched_getaffinity(0), "CPU unavailable")
    env = {**os.environ, **dict.fromkeys(THREADS, "1"), "PYTHONHASHSEED": "0"}
    output.parent.mkdir(parents=True, exist_ok=True)
    records = []
    with output.open("x") as journal:
        for job in schedule(cases, tiers):
            command = [
                "taskset",
                "-c",
                str(cpu),
                sys.executable,
                "-B",
                "-m",
                "benchmarks.index_order",
                "worker",
                "--data",
                str(folder),
                "--job",
                json.dumps(job),
            ]
            result = subprocess.run(
                command, env=env, check=True, text=True, stdout=subprocess.PIPE, timeout=3600
            )
            row = json.loads(result.stdout)
            journal.write(json.dumps(row, sort_keys=True) + "\n")
            journal.flush()
            os.fsync(journal.fileno())
            records.append(row)
            check(records, cases, tiers, complete=False)
            print(*job, row["ns"][PRIMARY] / 1e9, flush=True)
    check(records, cases, tiers)


def bootstrap_plan(n):
    """Compress all ordered paired resamples by multiplicities, without Monte Carlo."""
    import numpy as np

    groups = list(itertools.combinations_with_replacement(range(n), n))
    weights = [
        math.factorial(n) // math.prod(math.factorial(g.count(i)) for i in range(n)) for g in groups
    ]
    require(sum(weights) == n**n, "bootstrap mass")
    return np.array(groups), np.array(weights, dtype=np.int64)


def interval(ratios, weights):
    """Percentiles of the expanded distribution, using linear interpolation."""
    import numpy as np

    order = np.argsort(ratios)
    counts = weights[order].cumsum()
    values = ratios[order]

    def q(p):
        idx = (int(counts[-1]) - 1) * p
        low = values[counts.searchsorted(math.floor(idx), side="right")]
        high = values[counts.searchsorted(math.ceil(idx), side="right")]
        return float(low + (high - low) * (idx - math.floor(idx)))

    return [q(0.025), q(0.975)]


def summarize(records, cases, tiers):
    import numpy as np

    check(records, cases, tiers)
    groups, weights = bootstrap_plan(len(ROUNDS))
    result = []
    for tier, case in itertools.product(tiers, cases):
        timed = [r for r in records if r["job"][:2] == [case, tier] and r["job"][2] >= 0]
        by_role = [[r for r in timed if r["job"][-1] == role] for role in ROLES]
        for stage in STAGES:
            times = np.array([[r["ns"][stage] for r in run] for run in by_role])
            med = np.median(times, axis=1)
            boot = np.median(times[:, groups], axis=2)
            control = interval(boot[0] / boot[1], weights)
            speed = interval(boot[0] / boot[3], weights)
            extra = interval(boot[2] / boot[3], weights)
            stable = control[0] >= 0.95 and control[1] <= 1.05
            result.append(
                dict(
                    case=case,
                    tier=tier,
                    stage=stage,
                    rows=timed[0]["rows"],
                    matches=timed[0]["matches"],
                    requests=timed[0]["requests"],
                    median_ms=(med / 1e6).tolist(),
                    control=float(med[0] / med[1]),
                    control_ci=control,
                    ratio=float(med[0] / med[3]),
                    ratio_ci=speed,
                    incremental=float(med[2] / med[3]),
                    incremental_ci=extra,
                    qualifies=bool(stable and speed[0] >= 100),
                    peak_kib=[max(r["peak_kib"] for r in run) for run in by_role],
                )
            )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["download", "run", "worker", "audit"])
    parser.add_argument("--data", type=Path, default=Path("benchmark-results/inputs"))
    parser.add_argument("--output", type=Path, default=Path("benchmark-results/index-order.jsonl"))
    parser.add_argument("--tiers", nargs="+", choices=TIERS, default=["medium"])
    parser.add_argument("--cases", nargs="+", choices=CASES, default=list(CASES))
    parser.add_argument("--cpu", type=int)
    parser.add_argument("--job", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.mode == "download":
        base.download(args.data, args.cases, args.tiers)
    elif args.mode == "worker":
        print(json.dumps(worker(args.data, json.loads(args.job))))
    elif args.mode == "run":
        cpu = min(os.sched_getaffinity(0)) if args.cpu is None else args.cpu
        run(args.data, args.output, args.cases, args.tiers, cpu)
    else:
        records = list(map(json.loads, args.output.read_text().splitlines()))
        print(json.dumps(summarize(records, args.cases, args.tiers), indent=2))


if __name__ == "__main__":
    main()
