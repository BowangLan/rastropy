"""ZTF DR24 indexed catalog and repeated-visit queries. Run as a module on Linux."""

import argparse
import hashlib
import itertools
import json
import os
import platform
import re
import resource
import subprocess
import sys
import time
import urllib.request
import warnings
from contextlib import nullcontext
from pathlib import Path

from benchmarks.time_objects import ROUNDS, THREADS, TIERS, jobs, require, sha

BASE = "https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0"
FILES = {
    558: (899259, "d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30"),
    385: (835427, "b4e73cfc52c2b870b23c53ec2e6c20cad47ab792e06b6cfe24217af58c8366a1"),
    386: (788558, "7a31e348a0335c56e3e2815e148f13ec40b2c7314cdeeaa6d4e62f401b1d420a"),
    557: (1008991, "4fda1736d9280c670274305687174ed0055e08ac1411a9ae7708058272f44ec5"),
    605: (807604, "6e7c0c2fcdcef02ad1b6930ee9fe888835db0a6d1346430cc23b947bd9f4d8b3"),
}
# (input objects, requests, table rows, expected matches)
SIZES = {
    "catalog": [
        (256, 64, 256, 64),
        (65536, 4096, 65536, 4096),
        (899259, 65536, 899259, 65536),
        (4339839, 262144, 4339839, 262144),
    ],
    "visits": [
        (256, 64, 6183, 1009),
        (8192, 4096, 144957, 77036),
        (98304, 16384, 1803118, 303542),
        (899259, 65536, 18700759, 1364819),
    ],
}
STAGES = ("lookup", "selection", "file_to_table", "numpy_lookup")
HERE = Path(__file__).resolve()


def runner_id():
    files = (HERE, HERE.with_name("time_objects.py"))
    return hashlib.sha256("".join(sha(path) for path in files).encode()).hexdigest()


def fingerprint(paths):
    stats = (p.stat() for p in paths)
    return [(s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns) for s in stats]


def parts(case, tier):
    return tuple(FILES) if (case, tier) == ("catalog", "super") else (558,)


def input_path(root, part):
    return root / f"ztf-dr24-npix{part}.parquet"


def download(folder, cases, tiers):
    folder.mkdir(parents=True, exist_ok=True)
    for part in sorted({p for c in cases for t in tiers for p in parts(c, t)}):
        path = input_path(folder, part)
        if not path.exists():
            tmp = path.with_suffix(".part")
            url = f"{BASE}/Npix={part}/part0.snappy.parquet"
            with tmp.open("xb") as stream, urllib.request.urlopen(url, timeout=300) as src:
                while chunk := src.read(1 << 20):
                    stream.write(chunk)
            require(sha(tmp) == FILES[part][1], path.name)
            tmp.rename(path)
        require(sha(path) == FILES[part][1], path.name)


def arrays(folder, case, tier, ids_only=False):
    import numpy as np
    import pyarrow.parquet as pq

    objects = SIZES[case][TIERS.index(tier)][0]
    names = ["objectid"]
    if not ids_only:
        if case == "catalog":
            names.extend(["filterid", "objra", "objdec", "nepochs"])
        else:
            names.extend(["nepochs", "lightcurve.mag", "lightcurve.hmjd"])
    batches = []
    for part in parts(case, tier):
        with pq.ParquetFile(input_path(folder, part)) as source:
            n = min(objects, FILES[part][0])
            batch = next(source.iter_batches(n, columns=names, use_threads=False))
            require(len(batch) == n and source.metadata.num_rows == FILES[part][0], "object count")
            batches.append(batch)

    def values(name):
        chunks = [b.column(name).to_numpy(zero_copy_only=True) for b in batches]
        return chunks[0] if len(chunks) == 1 else np.concatenate(chunks)

    ids = values("objectid")
    require(len(ids) == objects and ids.dtype == np.int64, "ID layout")
    if ids_only:
        return ids
    if case == "catalog":
        return {k: values(k) for k in names}
    counts = values("nepochs")
    curves = batches[0].column("lightcurve")
    data = {"objectid": np.repeat(ids, counts)}
    for field in ("hmjd", "mag"):
        col = curves.field(field)
        require(np.array_equal(col.value_lengths().to_numpy(), counts), "invalid group sizes")
        data[field] = col.flatten().to_numpy(zero_copy_only=True)
    return data


def vector_search(engine, q):
    """Explicit NumPy alternative on the same verified all-hit int64 index."""
    import numpy as np

    values = np.asarray(engine.cols[0])
    labels = np.asarray(engine.row_index)
    lo = np.searchsorted(values, q)
    hi = np.searchsorted(values, q, side="right")
    counts = hi - lo
    require(np.all(counts > 0), "unknown ID")
    if np.all(counts == 1):
        return list(labels[lo])
    offset = np.cumsum(counts) - counts
    pos = np.repeat(lo - offset, counts) + np.arange(int(np.sum(counts)))
    return list(labels[pos])


def digest(array):
    import numpy as np

    a = np.asarray(array)
    require(a.flags.c_contiguous and not a.dtype.hasobject, "array layout")
    return hashlib.sha256(a).hexdigest()


def observe(t, selected, q, rows, expected):
    import numpy as np
    from astropy.table import Table

    require(type(rows) is list and all(type(row) is np.int64 for row in rows), "row types")
    require(len(rows) == len(selected) == expected, "multiplicity")
    require(t.colnames == selected.colnames and selected.meta == t.meta, "metadata")
    ids = np.asarray(selected["objectid"])
    groups = ids[np.r_[True, ids[1:] != ids[:-1]]]
    require(np.array_equal(groups, q), "request order")
    state = []
    for obj in (t, selected):
        require(type(obj) is Table and not obj.masked and obj.primary_key == ("objectid",), "class")
        require(len(obj.indices) == 1 and obj.indices[0].original, "index state")
        e = obj.indices[0].index.data
        state.extend(
            (digest(a), a.dtype.str, list(a.shape), list(a.strides), a.flags.num)
            for a in [*obj.columns.values(), e.cols[0], e.row_index]
        )
    labels = np.asarray(rows)
    for name in t.colnames:
        require(not np.shares_memory(t[name], selected[name]), "shared column")
        require(digest(np.asarray(t[name])[labels]) == digest(selected[name]), "payload order")
    return dict(
        request=digest(q),
        labels=digest(labels),
        state=hashlib.sha256(json.dumps(state).encode()).hexdigest(),
    )


def worker(data, case, tier, role, gate):
    import astropy
    import numpy as np
    import pyarrow
    from astropy.table import Table, index

    require(len(os.sched_getaffinity(0)) == 1, "pin one CPU")
    require(all(os.environ.get(k) == "1" for k in THREADS), "thread controls")
    require("rastropy" not in sys.modules, "Rastropy preloaded")
    paths = [input_path(data, p) for p in parts(case, tier)]
    before = fingerprint(paths)
    hashes = [sha(p) for p in paths]
    require(hashes == [FILES[p][1] for p in parts(case, tier)], "data hash")
    saved = index.TableLoc._get_row_idxs_as_list
    if role == "C":
        import rastropy as r
        import rastropy.table

        scope = r.accelerate_index_lookup
        native = sha(rastropy._native.__file__)
        root = Path(r.__file__).resolve().parent
        package = [
            sha(root / p)
            for p in ("__init__.py", "_config.py", "table/__init__.py", "table/_lookup.py")
        ]
    else:
        r, scope, native, package = None, nullcontext, None, None

    def load(which):
        t = Table(arrays(data, case, which), copy=False)
        t.add_index("objectid")
        return t

    objects, requests, n, expected = SIZES[case][TIERS.index(tier)]
    pos = np.random.default_rng(258).permutation(objects)[:requests]
    q = arrays(data, case, tier, ids_only=True)[pos]
    q.flags.writeable = False
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with scope():
            warm = load("smoke")
            probe = np.asarray(warm["objectid"])[:32]
            warm[warm.loc_indices[probe]]
            vector_search(warm.indices[0].index.data, probe)
        with r.capture_dispatch() if gate and r else nullcontext() as counts:
            cpu0 = time.process_time_ns()
            t0 = time.perf_counter_ns()
            with scope():
                t = load(tier)
                t1 = time.perf_counter_ns()
                rows = t.loc_indices[q]
                t2 = time.perf_counter_ns()
                selected = t[rows]
                t3 = time.perf_counter_ns()
            t4 = time.perf_counter_ns()
            cpu = time.process_time_ns() - cpu0
        t5 = time.perf_counter_ns()
        direct = vector_search(t.indices[0].index.data, q)
        t6 = time.perf_counter_ns()
    require(index.TableLoc._get_row_idxs_as_list is saved, "unrestored method")
    require(r is not None or "rastropy" not in sys.modules, "reference imported candidate")
    require(len(t) == n and direct == rows, "NumPy baseline disagrees")
    output = observe(t, selected, q, rows, expected)
    require(fingerprint(paths) == before, "input changed during measurement")
    return dict(
        identity=[
            platform.python_version(),
            astropy.__version__,
            np.__version__,
            pyarrow.__version__,
            platform.machine(),
            next(iter(os.sched_getaffinity(0))),
        ],
        runner=runner_id(),
        native=native,
        package=package,
        cpu_ns=cpu,
        input=hashes,
        rows=n,
        requests=requests,
        matches=len(rows),
        output=output,
        routes=sorted([*key, count] for key, count in (counts or {}).items()),
        ns=dict(zip(STAGES, [t2 - t1, t3 - t1, t4 - t0, t6 - t5], strict=True)),
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


def run(folder, output, cases, tiers, cpu):
    require(cpu in os.sched_getaffinity(0), "requested CPU unavailable")
    env = {**os.environ, **dict.fromkeys(THREADS, "1"), "PYTHONHASHSEED": "0"}
    output.parent.mkdir(parents=True, exist_ok=True)
    records = []
    with output.open("x") as journal:
        for job in jobs(cases, tiers):
            case, tier, turn, role = job
            command = [
                "taskset",
                "-c",
                str(cpu),
                sys.executable,
                "-B",
                "-m",
                "benchmarks.index_lookup",
                "worker",
                "--data",
                str(folder),
                "--job",
                json.dumps(job),
            ]
            result = subprocess.run(
                command, env=env, check=True, text=True, stdout=subprocess.PIPE, timeout=3600
            )
            record = dict(job=job, **json.loads(result.stdout))
            journal.write(json.dumps(record, sort_keys=True) + "\n")
            journal.flush()
            os.fsync(journal.fileno())
            records.append(record)
            validate(records, cases, tiers, complete=False)
            print(tier, case, turn, role, record["ns"]["file_to_table"] / 1e9, flush=True)
    validate(records, cases, tiers)


def validate(records, cases, tiers, complete=True):
    schedule = list(jobs(cases, tiers))
    require(0 < len(records) <= len(schedule), "row count")
    require(not complete or len(records) == len(schedule), "incomplete schedule")
    require(len(set(cases)) == len(cases) and len(set(tiers)) == len(tiers), "duplicate cell")
    anchors = {}
    native = set()
    runner = runner_id()
    package = None
    for record, job in zip(records, schedule[: len(records)], strict=True):
        case, tier, turn, role = job
        require(record["job"] == job and record["runner"] == runner, "schedule or runner")
        require(record["input"] == [FILES[p][1] for p in parts(case, tier)], "dataset")
        _, requests, n, matches = SIZES[case][TIERS.index(tier)]
        require(
            (record["rows"], record["requests"], record["matches"]) == (n, requests, matches),
            "size",
        )
        require(
            record["identity"] == records[0]["identity"] and len(record["identity"]) == 6,
            "runtime or CPU changed",
        )
        if role == "C":
            if package is None:
                package = record["package"]
            require(
                isinstance(package, list)
                and len(package) == 4
                and all(re.fullmatch("[0-9a-f]{64}", x) for x in package)
                and package == record["package"],
                "package",
            )
            native.add(record["native"])
            require(
                len(native) == 1 and re.fullmatch("[0-9a-f]{64}", record["native"] or ""),
                "native binary",
            )
        else:
            require(record["native"] is None and record["package"] is None, "stock role")
        routes = [["table.index_lookup", "rust", "1", 1]] if role == "C" and turn == -1 else []
        require(record["routes"] == routes, "route")
        out = record["output"]
        require(
            set(out) == {"request", "labels", "state"}
            and all(re.fullmatch("[0-9a-f]{64}", x) for x in out.values()),
            "output layout",
        )
        require(out == anchors.setdefault((case, tier), out), "output mismatch")
        ns = record["ns"]
        require(
            set(ns) == set(STAGES)
            and all(type(t) is int and t > 0 for t in ns.values())
            and ns["lookup"] < ns["selection"] < ns["file_to_table"],
            "timing",
        )
        require(type(record["peak_kib"]) is int and record["peak_kib"] > 0, "RSS")
        require(type(record["cpu_ns"]) is int and record["cpu_ns"] > 0, "CPU time")


def summarize(records, cases, tiers):
    import numpy as np

    validate(records, cases, tiers)
    # Every possible ordered six-round resample. Resample paired rounds together.
    index = np.array(list(itertools.product(range(len(ROUNDS)), repeat=len(ROUNDS))))
    result = []
    for tier, case in itertools.product(tiers, cases):
        rows = [r for r in records if r["job"][:2] == [case, tier] and r["job"][2] >= 0]
        by_role = [[r for r in rows if r["job"][3] == role] for role in "ABC"]
        for stage in STAGES:
            data = np.array([[r["ns"][stage] for r in role] for role in by_role])
            med = np.median(data, axis=1)
            boot = np.median(data[:, index], axis=2)
            control, speed = med[0] / med[1:]
            bounds = np.quantile(boot[0] / boot[1:], [0.025, 0.975], axis=1).T
            stable = bounds[0, 0] >= 0.95 and bounds[0, 1] <= 1.05
            result.append(
                dict(
                    tier=tier,
                    case=case,
                    stage=stage,
                    rows=rows[0]["rows"],
                    requests=rows[0]["requests"],
                    matches=rows[0]["matches"],
                    median_ms=(med / 1e6).tolist(),
                    ratio=float(speed),
                    control=float(control),
                    control_ci=bounds[0].tolist(),
                    ratio_ci=bounds[1].tolist(),
                    qualifies=bool(stage != "numpy_lookup" and stable and bounds[1, 0] >= 100),
                    peak_kib=[max(r["peak_kib"] for r in role) for role in by_role],
                )
            )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["download", "run", "worker", "audit"])
    parser.add_argument("--data", type=Path, default=Path("benchmark-results/inputs"))
    parser.add_argument("--output", type=Path, default=Path("benchmark-results/index-lookup.jsonl"))
    parser.add_argument("--cases", nargs="+", choices=SIZES, default=list(SIZES))
    parser.add_argument("--tiers", nargs="+", choices=TIERS, default=["smoke"])
    parser.add_argument("--cpu", type=int)
    parser.add_argument("--job", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.mode == "download":
        download(args.data, args.cases, args.tiers)
    elif args.mode == "worker":
        case, tier, turn, role = json.loads(args.job)
        print(json.dumps(worker(args.data, case, tier, role, turn == -1)))
    elif args.mode == "run":
        cpu = min(os.sched_getaffinity(0)) if args.cpu is None else args.cpu
        run(args.data, args.output, args.cases, args.tiers, cpu)
    else:
        records = [json.loads(line) for line in args.output.read_text().splitlines()]
        print(json.dumps(summarize(records, args.cases, args.tiers), indent=2))


if __name__ == "__main__":
    main()
