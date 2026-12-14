"""Survey clocks through Astropy's numeric timestamp APIs, one process per trial."""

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
import warnings
from contextlib import nullcontext
from pathlib import Path

from benchmarks.index_order import bootstrap_plan, interval
from benchmarks.time_objects import DATA, FERMI, THREADS, TIERS, WISE, download, jobs, require, sha

PATTERN = "%Y-%m-%dT%H:%M:%S.%fZ"
FILES = {"wise": WISE, "fermi": FERMI}
SIZES = {"wise": (512, 16384, 131072, 732246), "fermi": (512, 16384, 131072, 1048576)}
STAGES = ("file_to_iso", "read_clock", "strftime", "strptime", "iso", "parse_to_iso", "direct_z")
HERE = Path(__file__).resolve()
DIGEST = re.compile("[0-9a-f]{64}")


def runner():
    return [sha(HERE.with_name(f"{s}.py")) for s in ("time_text", "time_objects", "index_order")]


def routes(case):
    which = "repeated" if case == "wise" else "distinct"
    return [
        ["time.format", "rust", "ERFA calendar fields; native Unicode assembly", 1],
        ["time.strftime", "rust", which, 1],
        ["time.strptime", "rust", which, 1],
        ["time.utc_strings", "rust", which, 1],
    ]


def load_clock(path, case, n):
    import numpy as np
    import pyarrow.parquet as pq
    from astropy.io import fits
    from astropy.time import Time

    if case == "wise":
        with pq.ParquetFile(path) as data:
            batches = data.iter_batches(batch_size=n, columns=["mjd"], use_threads=False)
            values = next(batches).column(0).to_numpy()
            clock = Time(values, format="mjd", scale="utc", precision=6)
    else:
        with fits.open(path, memmap=True) as hdus:
            events = hdus["EVENTS"]
            h = events.header
            require((h["TIMEUNIT"], h["TIMESYS"], h["TIMEZERO"]) == ("s", "TT", 0), "FITS time")
            values = events.data["TIME"][:n]
            tt = Time(
                np.full(n, h["MJDREFI"]),
                h["MJDREFF"] + values / 86400,
                format="mjd",
                scale="tt",
                precision=6,
            )
            clock = tt.utc
    require(len(clock) == n, "short input")
    return clock


def array(a):
    return [
        hashlib.sha256(memoryview(a).cast("B")).hexdigest(),
        a.dtype.str,
        list(a.shape),
        list(a.strides),
        a.flags.num,
        a.base is None,
    ]


def clock_state(t):
    return {
        "class": [type(t).__module__, type(t).__qualname__, type(t._time).__name__],
        "state": [t.scale, t.format, t.precision, t.in_subfmt, t.out_subfmt, t.location is None],
        "cache": {k: sorted(map(str, v)) for k, v in vars(t).get("cache", {}).items()},
        "jd": [array(t.jd1), array(t.jd2)],
    }


def trial(path, case, n, scope):
    import numpy as np
    from astropy.time import Time

    now = time.perf_counter_ns
    cpu = time.process_time_ns()
    begin = now()
    with scope():
        t0 = now()
        source = load_clock(path, case, n)
        t1 = now()
        text = source.strftime(PATTERN)
        t2 = now()
        parsed = Time.strptime(text, PATTERN)
        t3 = now()
        iso = parsed.iso
        t4 = now()
    wall = now() - begin
    cpu = time.process_time_ns() - cpu
    primary_peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    before = array(text)
    alternate = now()
    with scope():
        direct = Time(text, format="isot")
    direct_ns = now() - alternate
    both_peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    require(before == array(text), "mutated timestamp array")
    require(type(source) is type(parsed) is type(direct) is Time, "unexpected class")
    require(not np.shares_memory(iso, text), "aliased output")
    return {
        "ns": dict(
            zip(STAGES, (wall, t1 - t0, t2 - t1, t3 - t2, t4 - t3, t4 - t2, direct_ns), strict=True)
        ),
        "cpu_ns": cpu,
        "peak_kib": primary_peak,
        "both_peak_kib": both_peak,
        "output": {
            "text": before,
            "iso": array(iso),
            "source": clock_state(source),
            "parsed": clock_state(parsed),
            "direct": clock_state(direct),
            "unique_text": len(set(text)),
        },
    }


def worker(folder, job):
    import astropy
    import erfa
    import numpy as np
    import pyarrow
    from astropy.time import Time
    from astropy.utils import iers

    case, tier, turn, role = job
    cpus = os.sched_getaffinity(0)
    require(len(cpus) == 1 and all(os.environ.get(k) == "1" for k in THREADS), "thread settings")
    require(os.environ.get("PYTHONHASHSEED") == "0", "hash seed")
    path = folder / FILES[case]
    digest = sha(path)
    require(digest == DATA[path.name][0], "wrong file")
    n = SIZES[case][TIERS.index(tier)]
    iers.conf.auto_download = False
    saved = [vars(Time)[k] for k in ("strptime", "strftime")]
    scope = capture = nullcontext
    native = python = None
    if role == "C":
        import rastropy as r
        from rastropy import _native
        from rastropy.time import _text

        scope = r.accelerate_time_strings
        capture = r.capture_dispatch if turn == -1 else nullcontext
        native = sha(_native.__file__)
        python = [sha(p) for p in (r.__file__, r.time.__file__, _text.__file__)]
    with warnings.catch_warnings(record=True) as errors:
        warnings.simplefilter("always")
        trial(path, case, 512, scope)
        with capture() as counts:
            row = trial(path, case, n, scope)
    require(not errors, [str(w.message) for w in errors])
    require(saved == [vars(Time)[k] for k in ("strptime", "strftime")], "leaked scope")
    require(("rastropy" in sys.modules) == (role == "C"), "wrong backend")
    return dict(
        job=job,
        runner=runner(),
        input=digest,
        rows=n,
        python=python,
        native=native,
        identity=[
            platform.python_version(),
            astropy.__version__,
            np.__version__,
            erfa.__version__,
            pyarrow.__version__,
            platform.machine(),
            next(iter(cpus)),
        ],
        routes=sorted([*key, count] for key, count in (counts or {}).items()),
        **row,
    )


def run(folder, output, tiers, cpu):
    require(cpu in os.sched_getaffinity(0), "requested CPU unavailable")
    env = {**os.environ, **dict.fromkeys(THREADS, "1"), "PYTHONHASHSEED": "0"}
    output.parent.mkdir(parents=True, exist_ok=True)
    records = []
    with output.open("x") as journal:
        for job in jobs(FILES, tiers):
            command = [
                "taskset",
                "-c",
                str(cpu),
                sys.executable,
                "-B",
                "-m",
                "benchmarks.time_text",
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
            validate(records, tiers, complete=False)
            print(*job, row["ns"]["file_to_iso"] / 1e9, flush=True)
    validate(records, tiers)


def validate_output(out, n):
    def check_array(a, dtype, stride):
        require(
            len(a) == 6
            and DIGEST.fullmatch(a[0])
            and a[1:4] == [dtype, [n], [stride]]
            and type(a[4]) is int
            and type(a[5]) is bool,
            "array signature",
        )

    check_array(out["text"], "<U27", 108)
    check_array(out["iso"], "<U23", 92)
    require(type(out["unique_text"]) is int and 0 < out["unique_text"] <= n, "unique count")
    for key in ("source", "parsed", "direct"):
        obj = out[key]
        fmt, form, precision = ("TimeMJD", "mjd", 6) if key == "source" else ("TimeISOT", "isot", 3)
        require(obj["class"] == ["astropy.time.core", "Time", fmt], "class")
        require(obj["state"] == ["utc", form, precision, "*", "*", True], "time metadata")
        cache = {"format": ["('iso', '*', 'astropy')"]} if key == "parsed" else {}
        require(obj["cache"] == cache and len(obj["jd"]) == 2, "cache or two-part date")
        for part in obj["jd"]:
            check_array(part, "<f8", 8)


def validate(records, tiers, complete=True):
    require(tiers and len(set(tiers)) == len(tiers) and set(tiers) <= set(TIERS), "invalid tiers")
    schedule = list(jobs(FILES, tiers))
    require(0 < len(records) <= len(schedule), "record count")
    require(not complete or len(records) == len(schedule), "incomplete")
    expected = runner()
    anchors = {}
    binaries = set()
    for row, job in zip(records, schedule[: len(records)], strict=True):
        case, tier, turn, role = job
        require(job == row["job"] and expected == row["runner"], "order or runner")
        identity = row["identity"]
        require(
            identity == records[0]["identity"]
            and len(identity) == 7
            and identity[1] == "7.2.4"
            and identity[3] == "2.0.1.5"
            and type(identity[6]) is int,
            "runtime",
        )
        require(row["input"] == DATA[FILES[case]][0], "input")
        n = SIZES[case][TIERS.index(tier)]
        require(row["rows"] == n, "size")
        if role == "C":
            binary = (row["native"], *row["python"])
            binaries.add(binary)
            require(
                len(binary) == 4
                and all(DIGEST.fullmatch(v) for v in binary)
                and len(binaries) == 1,
                "binary or package",
            )
        else:
            require(row["native"] is None and row["python"] is None, "stock imports")
        gate = role == "C" and turn == -1
        require(row["routes"] == (routes(case) if gate else []), "dispatch")
        ns = row["ns"]
        require(
            set(ns) == set(STAGES)
            and all(
                type(t) is int and t > 0
                for t in (*ns.values(), row["cpu_ns"], row["peak_kib"], row["both_peak_kib"])
            ),
            "measurements",
        )
        require(
            row["peak_kib"] <= row["both_peak_kib"]
            and ns["parse_to_iso"] == ns["strptime"] + ns["iso"]
            and ns["file_to_iso"] >= ns["read_clock"] + ns["strftime"] + ns["parse_to_iso"],
            "timing",
        )
        out = row["output"]
        validate_output(out, n)
        require(out == anchors.setdefault((case, tier), out), "stock parity")


def summarize(records, tiers):
    import numpy as np

    validate(records, tiers)
    groups, weights = bootstrap_plan(6)
    result = []
    for tier in tiers:
        for case in FILES:
            timed = [r for r in records if r["job"][:2] == [case, tier] and r["job"][2] >= 0]
            runs = [[r for r in timed if r["job"][-1] == k] for k in "ABC"]
            for stage in STAGES:
                times = np.array([[r["ns"][stage] for r in run] for run in runs])
                med = np.median(times, axis=1)
                boot = np.median(times[:, groups], axis=2)
                control = interval(boot[0] / boot[1], weights)
                speed = interval(boot[0] / boot[2], weights)
                stable = control[0] >= 0.95 and control[1] <= 1.05
                result.append(
                    dict(
                        case=case,
                        tier=tier,
                        stage=stage,
                        rows=timed[0]["rows"],
                        unique=timed[0]["output"]["unique_text"],
                        median_ms=(med / 1e6).tolist(),
                        control=float(med[0] / med[1]),
                        control_ci=control,
                        ratio=float(med[0] / med[2]),
                        ratio_ci=speed,
                        stable=bool(stable),
                        qualifies=bool(
                            tier != "smoke"
                            and stage == "file_to_iso"
                            and stable
                            and speed[0] >= 100
                        ),
                        peak_kib=[max(r["peak_kib"] for r in run) for run in runs],
                    )
                )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["fetch", "worker", "run", "audit"])
    parser.add_argument("--data", type=Path, default=Path("benchmark-results/inputs"))
    parser.add_argument("--output", type=Path)
    parser.add_argument("--tiers", nargs="+", choices=TIERS, default=TIERS[1:])
    parser.add_argument("--cpu", type=int, default=1)
    parser.add_argument("--job", type=json.loads)
    args = parser.parse_args()
    if args.mode == "fetch":
        download(args.data)
    elif args.mode == "worker":
        print(json.dumps(worker(args.data, args.job)))
    elif args.output is None:
        parser.error("run and audit require --output")
    elif args.mode == "run":
        run(args.data, args.output, args.tiers, args.cpu)
    else:
        records = [json.loads(line) for line in args.output.read_text().splitlines()]
        print(json.dumps(summarize(records, args.tiers), indent=2))


if __name__ == "__main__":
    main()
