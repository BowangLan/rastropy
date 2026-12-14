"""Adaptive time and energy products from actual Fermi LAT photon events."""

import argparse
import hashlib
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

from benchmarks.index_order import bootstrap_plan, interval
from benchmarks.time_objects import DATA, FERMI, THREADS, TIERS, jobs, require, sha

SIZES = {
    "arrival": (512, 2048, 8192, 32768),
    "spectrum": (512, 2048, 8192, 32768),
    "minutes": (16384, 131072, 1048576, 3776789),
}
CASES = tuple(SIZES)
THRESHOLD = "file_to_table"
STAGES = (THRESHOLD, "read_prepare", "partition", "assemble")
HERE = Path(__file__).resolve()
HEX = re.compile("[0-9a-f]{64}")


def code():
    return [
        sha(HERE.with_name(name + ".py"))
        for name in ("photon_blocks", "index_order", "time_objects")
    ]


def fetch(folder):
    folder.mkdir(exist_ok=True, parents=True)
    path = folder / FERMI
    digest, url = DATA[FERMI]
    if not path.exists():
        part = folder / (FERMI + ".part")
        with part.open("xb") as output, urllib.request.urlopen(url, timeout=300) as stream:
            while chunk := stream.read(1 << 20):
                output.write(chunk)
        require(sha(part) == digest, "download")
        part.rename(path)
    require(sha(path) == digest, "file")


def live_seconds(times, start, stop):
    """Elapsed time after excising gaps between the file's good time intervals."""
    import numpy as np

    require(
        len(start) > 0
        and len(start) == len(stop)
        and (start < stop).all()
        and (start[1:] >= stop[:-1]).all(),
        "invalid good time intervals",
    )
    index = np.searchsorted(start, times, side="right") - 1
    require(index.min() >= 0 and (times <= stop[index]).all(), "outside good time")
    return (times - start[index]) + np.r_[0.0, np.cumsum(stop - start)][index]


def load(path, case, n):
    import numpy as np
    from astropy.io import fits

    with fits.open(path, memmap=True) as hdus:
        event = hdus["EVENTS"]
        header = event.header
        require(len(event.data) >= n, "short input")
        if case == "spectrum":
            require((header["TTYPE1"], header["TUNIT1"]) == ("ENERGY", "MeV"), "energy unit")
            return event.data["ENERGY"][:n].copy(), None
        good = hdus["GTI"].data
        require(
            (header["TTYPE10"], header["TUNIT10"], header["TIMEZERO"]) == ("TIME", "s", 0),
            "time unit",
        )
        seconds = live_seconds(event.data["TIME"][:n], good["START"], good["STOP"])
    if case == "arrival":
        return seconds, None
    require(case == "minutes" and np.all(seconds[1:] >= seconds[:-1]), "time order")
    # Use complete minutes only. Include empty minutes and keep raw counts.
    m = int(seconds[-1] // 60.0)
    return 30.0 + 60.0 * np.arange(m), np.bincount((seconds // 60.0).astype(np.int64))[:m]


def array(a):
    import numpy as np

    v = np.asarray(a)
    return [
        v.dtype.str,
        list(v.shape),
        list(v.strides),
        v.flags.num,
        hashlib.sha256(np.ascontiguousarray(v).view(np.uint8)).hexdigest(),
    ]


def measure(path, case, n, scope):
    import numpy as np
    from astropy import units as u
    from astropy.stats import bayesian_blocks, histogram
    from astropy.table import QTable

    now = time.perf_counter_ns
    cpu = time.process_time_ns()
    begin = now()
    with scope():
        t0 = now()
        values, weights = load(path, case, n)
        t1 = now()
        if case == "spectrum":
            counts, edges = histogram(values, bins="blocks")
        else:
            edges = bayesian_blocks(values, x=weights, fitness="events")
        t2 = now()
        bounds = edges.copy()
        if case != "spectrum":
            if weights is not None:
                # The first and last coordinates are cell centers. Display
                # their full width while preserving the original fit edges.
                bounds[0] -= 30.0
                bounds[-1] += 30.0
            counts = np.histogram(values, bins=bounds, weights=weights)[0]
        unit = u.MeV if case == "spectrum" else u.s
        table = QTable(
            {
                "lo": bounds[:-1] * unit,
                "hi": bounds[1:] * unit,
                "counts": counts * u.ct,
                "density": (counts / np.diff(bounds)) * (u.ct / unit),
            }
        )
        t3 = now()
    wall = now() - begin
    cpu = time.process_time_ns() - cpu
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    used = n if weights is None else int(weights.sum())
    require(
        len(table) > 0 and int(counts.sum()) == used and (np.diff(bounds) > 0).all(), "partition"
    )
    output = dict(
        events=used,
        points=len(values),
        unique=len(np.unique(values)),
        blocks=len(counts),
        input=array(values),
        weights=None if weights is None else array(weights),
        edges=array(edges),
        counts=array(counts),
        table_class=type(table).__qualname__,
        columns=[
            [k, type(v).__qualname__, str(v.unit), array(v.value)] for k, v in table.columns.items()
        ],
    )
    return dict(
        ns=dict(zip(STAGES, (wall, t1 - t0, t2 - t1, t3 - t2), strict=True)),
        cpu_ns=cpu,
        peak_kib=peak,
        output=output,
    )


def worker(folder, job):
    import astropy
    import numpy as np
    from astropy.stats import Events, bayesian_blocks
    from astropy.utils import iers

    case, tier, turn, role = job
    path = folder / FERMI
    digest = sha(path)
    require(digest == DATA[FERMI][0], "file")
    affinity = os.sched_getaffinity(0)
    require(
        len(affinity) == 1
        and all(os.environ.get(k) == "1" for k in THREADS)
        and os.environ.get("PYTHONHASHSEED") == "0",
        "CPU or environment",
    )
    n = SIZES[case][TIERS.index(tier)]
    iers.conf.auto_download = False
    scope = capture = nullcontext
    build = None
    saved = Events.fit
    if role == "C":
        import rastropy as r
        from rastropy import _native
        from rastropy.stats import _events

        scope = r.accelerate_bayesian_blocks
        capture = r.capture_dispatch if turn == -1 else nullcontext
        build = [sha(v.__file__) for v in (_native, r, _events)]
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        measure(path, case, SIZES[case][0], scope)
        with capture() as calls:
            record = measure(path, case, n, scope)
    require(not seen, [str(w.message) for w in seen])
    require(Events.fit is saved and astropy.stats.bayesian_blocks is bayesian_blocks, "scope")
    require(("rastropy" in sys.modules) == (role == "C"), "imports")
    return dict(
        job=job,
        runner=code(),
        file=digest,
        build=build,
        rows=n,
        runtime=[
            platform.python_version(),
            astropy.__version__,
            np.__version__,
            platform.machine(),
            next(iter(affinity)),
        ],
        dispatch=sorted([*k, v] for k, v in (calls or {}).items()),
        **record,
    )


def run(folder, output, cpu, cases, tiers):
    require(cpu in os.sched_getaffinity(0), "CPU unavailable")
    output.parent.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, **dict.fromkeys(THREADS, "1"), "PYTHONHASHSEED": "0"}
    records = []
    with output.open("x") as log:
        for job in jobs(cases, tiers):
            command = [
                "taskset",
                "-c",
                str(cpu),
                sys.executable,
                "-B",
                "-m",
                "benchmarks.photon_blocks",
                "worker",
                "--data",
                str(folder),
                "--job",
                json.dumps(job),
            ]
            result = subprocess.run(
                command, check=True, env=env, text=True, stdout=subprocess.PIPE, timeout=3600
            )
            row = json.loads(result.stdout)
            log.write(json.dumps(row, sort_keys=True) + "\n")
            log.flush()
            os.fsync(log.fileno())
            records.append(row)
            validate(records, cases, tiers, complete=False)
            print(*job, row["ns"][THRESHOLD] / 1e9, row["output"]["blocks"], flush=True)
    validate(records, cases, tiers)


def check_output(out, case, n):
    def signature(signature, dtype, length):
        require(
            len(signature) == 5
            and signature[:2] == [dtype, [length]]
            and len(signature[2]) == 1
            and type(signature[2][0]) is int
            and type(signature[3]) is int
            and HEX.fullmatch(signature[4]),
            "array",
        )

    points, unique, events, blocks = [out[k] for k in ("points", "unique", "events", "blocks")]
    require(
        all(type(v) is int for v in (points, unique, events, blocks))
        and 1 <= blocks < unique <= points <= n
        and 0 < events <= n,
        "sizes",
    )
    if case == "minutes":
        require(points == unique and points < n, "minute count")
        signature(out["weights"], "<i8", points)
    else:
        require(events == points == n and out["weights"] is None, "event count")
    signature(out["input"], ">f4" if case == "spectrum" else "<f8", points)
    signature(out["edges"], "<f8", blocks + 1)
    signature(out["counts"], "<i8", blocks)
    unit = "MeV" if case == "spectrum" else "s"
    require(out["table_class"] == "QTable" and len(out["columns"]) == 4, "table")
    for (key, expected), col in zip(
        [("lo", unit), ("hi", unit), ("counts", "ct"), ("density", "ct / " + unit)],
        out["columns"],
        strict=True,
    ):
        require(col[:3] == [key, "Quantity", expected], "columns")
        signature(col[3], "<f8", blocks)


def validate(records, cases, tiers, complete=True):
    require(cases and set(cases) <= set(CASES) and len(cases) == len(set(cases)), "cases")
    require(tiers and set(tiers) <= set(TIERS) and len(tiers) == len(set(tiers)), "tiers")
    plan = list(jobs(cases, tiers))
    require(
        0 < len(records) <= len(plan) and (not complete or len(plan) == len(records)), "schedule"
    )
    runner = code()
    builds = set()
    controls = {}
    for job, r in zip(plan[: len(records)], records, strict=True):
        case, tier, turn, role = job
        n = SIZES[case][TIERS.index(tier)]
        require(r["job"] == job and r["rows"] == n, "order or size")
        require(r["runner"] == runner and r["file"] == DATA[FERMI][0], "runner or file")
        require(
            r["runtime"] == records[0]["runtime"]
            and len(r["runtime"]) == 5
            and r["runtime"][1] == "7.2.4"
            and type(r["runtime"][-1]) is int,
            "runtime",
        )
        if role == "C":
            require(
                isinstance(r["build"], list)
                and len(r["build"]) == 3
                and all(HEX.fullmatch(h) for h in r["build"]),
                "build",
            )
            builds.add(tuple(r["build"]))
            require(len(builds) == 1, "binary or package drift")
        else:
            require(r["build"] is None, "stock imports")
        expected = [["stats.bayesian_blocks", "rust", "", 1]] if turn == -1 and role == "C" else []
        require(r["dispatch"] == expected, "dispatch")
        ns = r["ns"]
        require(
            set(ns) == set(STAGES)
            and all(type(t) is int and t > 0 for t in (*ns.values(), r["cpu_ns"], r["peak_kib"])),
            "measurements",
        )
        require(ns[THRESHOLD] >= sum(ns[k] for k in STAGES[1:]), "timing")
        check_output(r["output"], case, n)
        require(r["output"] == controls.setdefault((case, tier), r["output"]), "stock mismatch")


def summarize(records, cases, tiers):
    import numpy as np

    validate(records, cases, tiers)
    groups, weights = bootstrap_plan(6)
    rows = []
    for tier in tiers:
        for case in cases:
            runs = [r for r in records if r["job"][:2] == [case, tier] and r["job"][2] >= 0]
            by_role = [[r for r in runs if r["job"][3] == role] for role in "ABC"]
            for stage in STAGES:
                times = np.array([[r["ns"][stage] for r in run] for run in by_role])
                med = np.median(times, axis=1)
                boot = np.median(times[:, groups], axis=2)
                speed = interval(boot[0] / boot[2], weights)
                control = interval(boot[0] / boot[1], weights)
                stable = control[0] >= 0.95 and control[1] <= 1.05
                rows.append(
                    dict(
                        case=case,
                        tier=tier,
                        stage=stage,
                        rows=runs[0]["rows"],
                        **{
                            k: runs[0]["output"][k]
                            for k in ("events", "points", "unique", "blocks")
                        },
                        median_ms=(med / 1e6).tolist(),
                        control=float(med[0] / med[1]),
                        control_ci=control,
                        ratio=float(med[0] / med[2]),
                        ratio_ci=speed,
                        stable=bool(stable),
                        qualifies=bool(
                            stage == THRESHOLD and tier != "smoke" and stable and speed[0] >= 100
                        ),
                        peak_kib=[max(r["peak_kib"] for r in run) for run in by_role],
                    )
                )
    return rows


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("mode", choices=["fetch", "run", "worker", "audit"])
    cli.add_argument("--data", type=Path, default=Path("benchmark-results/inputs"))
    cli.add_argument("--cpu", type=int, default=1)
    cli.add_argument("--output", type=Path)
    cli.add_argument("--job", type=json.loads)
    cli.add_argument("--tiers", nargs="+", choices=TIERS, default=TIERS[1:])
    cli.add_argument("--cases", nargs="+", choices=CASES, default=CASES)
    args = cli.parse_args()
    if args.mode == "fetch":
        fetch(args.data)
    elif args.mode == "worker":
        print(json.dumps(worker(args.data, args.job)))
    elif args.output is None:
        cli.error("run and audit require --output")
    elif args.mode == "run":
        run(args.data, args.output, args.cpu, args.cases, args.tiers)
    else:
        records = [json.loads(line) for line in args.output.read_text().splitlines()]
        print(json.dumps(summarize(records, args.cases, args.tiers), indent=2))


if __name__ == "__main__":
    main()
