"""File-to-Python clock benchmarks with fresh workers and a second stock control."""

import argparse
import datetime as dt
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

WISE = "neowise-y1-k5-0.parquet"
FERMI = "fermi-w448.fits"
DATA = {
    WISE: (
        "7784502c65d081324991a1e26a0d353c90f711590a32754d3d5e39d24af77ffb",
        "https://nasa-irsa-wise.s3.us-west-2.amazonaws.com/wise/neowiser/catalogs/p1bs_psd/"
        "healpix_k5/year1/neowiser-healpix_k5-year1.parquet/healpix_k0=0/healpix_k5=0/"
        "part0.snappy.parquet",
    ),
    FERMI: (
        "d3454db4acd144c19da2a9c538e20f6b30bcd7f0766b62ad3fd3cf0fd93427b0",
        "https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/photon/"
        "lat_photon_weekly_w448_p305_v001.fits",
    ),
}
SIZES = {
    "utc": (512, 4096, 16384, 65536),
    "naive": (512, 32768, 262144, 732246),
    "cadence": (512, 32768, 131072, 1048576),
}
TIERS = ("smoke", "medium", "large", "super")
ROUNDS = ("ABC", "BCA", "CAB", "CBA", "ACB", "BAC")
STAGES = ("export", "file_to_objects", "import", "roundtrip")
THREADS = (
    "OPENBLAS_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "MKL_NUM_THREADS",
    "OMP_NUM_THREADS",
    "RAYON_NUM_THREADS",
)
HERE = Path(__file__).resolve()


def require(test, error):
    if not test:
        raise ValueError(error)


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def download(folder):
    folder.mkdir(parents=True, exist_ok=True)
    for name, (digest, url) in DATA.items():
        path = folder / name
        if not path.exists():
            tmp = folder / (name + ".part")
            with tmp.open("xb") as output, urllib.request.urlopen(url, timeout=300) as stream:
                while chunk := stream.read(1 << 20):
                    output.write(chunk)
            require(sha(tmp) == digest, name)
            tmp.rename(path)
        require(sha(path) == digest, name)


def filename(case):
    return FERMI if case == "cadence" else WISE


def clock_digest(values, case):
    """Encode all public fields losslessly. Hash chunks to bound scratch storage."""
    import struct

    hasher = hashlib.sha256()
    block = bytearray()
    zone = dt.timezone.utc if case == "utc" else None
    for val in values:
        if case == "cadence":
            require(type(val) is dt.timedelta, "wrong duration type")
            block.extend(struct.pack("<iII", val.days, val.seconds, val.microseconds))
        else:
            require(type(val) is dt.datetime and val.tzinfo is zone, "wrong date type or tz")
            block.extend(
                struct.pack(
                    "<H6BI",
                    val.year,
                    val.month,
                    val.day,
                    val.hour,
                    val.minute,
                    val.second,
                    val.fold,
                    val.microsecond,
                )
            )
        if len(block) >= 1 << 18:
            hasher.update(block)
            block.clear()
    hasher.update(block)
    return hasher.hexdigest()


def worker(data, case, tier, role, gate):
    import astropy
    import erfa
    import numpy as np
    import pyarrow
    import pyarrow.parquet as pq
    from astropy.io import fits
    from astropy.time import Time, TimeDelta, formats
    from astropy.utils import iers

    iers.conf.auto_download = False
    n = SIZES[case][TIERS.index(tier)]
    name = filename(case)
    path = data / name
    digest = sha(path)
    require(digest == DATA[name][0], "input digest")
    require(len(os.sched_getaffinity(0)) == 1, "pin one CPU")
    require(all(os.environ.get(k) == "1" for k in THREADS), "thread controls")
    require("rastropy" not in sys.modules, "Rastropy preloaded")

    def original():
        date, delta = formats.TimeDatetime, formats.TimeDeltaDatetime
        return (date.set_jds, date.to_value, date.value, delta.set_jds, delta.value)

    saved = original()
    if role == "C":
        import rastropy as r
        import rastropy.time

        scope = r.accelerate_datetime
        native = sha(rastropy._native.__file__)
    else:
        r, scope, native = None, nullcontext, None

    def load(size):
        if case == "cadence":
            with fits.open(path, memmap=True) as hdus:
                stamps = hdus["EVENTS"].data["TIME"][: size + 1]
                return TimeDelta(np.diff(stamps), format="sec", scale="tt")
        with pq.ParquetFile(path) as file:
            table = next(file.iter_batches(batch_size=size, columns=["mjd"], use_threads=False))
            return Time(table.column(0).to_numpy(), format="mjd", scale="utc")

    def export(x):
        return x.to_datetime(timezone=dt.timezone.utc) if case == "utc" else x.to_datetime()

    cls = TimeDelta if case == "cadence" else Time
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with scope():
            warm = load(256)
            cls(export(warm), scale=warm.scale, format="datetime")
        with r.capture_dispatch() if gate and r else nullcontext() as counts:
            t0 = time.perf_counter_ns()
            with scope():
                x = load(n)
                t1 = time.perf_counter_ns()
                objects = export(x)
                t2 = time.perf_counter_ns()
            t3 = time.perf_counter_ns()
            with scope():
                restored = cls(objects, scale=x.scale, format="datetime")
            t4 = time.perf_counter_ns()
    require(original() == saved, "unrestored format hooks")
    require(r is not None or "rastropy" not in sys.modules, "contaminated reference")
    require(
        type(objects) is np.ndarray and objects.shape == (n,) and objects.dtype == object,
        "object layout",
    )
    require(
        objects.flags.owndata and objects.flags.writeable and objects.flags.c_contiguous,
        "object ownership",
    )
    require(type(restored) is type(x) is cls and restored.scale == x.scale, "class or scale")
    require(not np.shares_memory(restored.jd1, restored.jd2), "aliased Julian dates")
    parts = []
    for part in (x.jd1, x.jd2, restored.jd1, restored.jd2):
        require(
            part.shape == (n,) and part.dtype == np.float64 and part.flags.c_contiguous,
            "Julian layout",
        )
        parts.append([hashlib.sha256(part).hexdigest(), part.flags.num, list(part.strides)])
    return {
        "identity": [
            platform.python_version(),
            astropy.__version__,
            np.__version__,
            erfa.__version__,
            pyarrow.__version__,
            platform.machine(),
            next(iter(os.sched_getaffinity(0))),
        ],
        "runner": sha(HERE),
        "native": native,
        "input": digest,
        "rows": n,
        "output": {
            "objects": clock_digest(objects, case),
            "flags": objects.flags.num,
            "jd": parts,
            "scale": x.scale,
            "format": restored.format,
        },
        "routes": sorted([*key, count] for key, count in (counts or {}).items()),
        "ns": dict(zip(STAGES, [t2 - t1, t3 - t0, t4 - t3, t4 - t0], strict=True)),
        "peak_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }


def jobs(cases, tiers):
    for tier, case in itertools.product(tiers, cases):
        for turn, order in enumerate(("AC", *ROUNDS), start=-1):
            for role in order:
                yield [case, tier, turn, role]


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
                str(HERE),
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
            print(tier, case, turn, role, record["ns"]["roundtrip"] / 1e9, flush=True)
    validate(records, cases, tiers)


def validate(records, cases, tiers, complete=True):
    schedule = list(jobs(cases, tiers))
    require(0 < len(records) <= len(schedule), "row count")
    require(not complete or len(records) == len(schedule), "incomplete schedule")
    require(len(set(cases)) == len(cases) and len(set(tiers)) == len(tiers), "duplicate cell")
    anchors = {}
    native = set()
    runner = sha(HERE)
    for record, job in zip(records, schedule[: len(records)], strict=True):
        case, tier, turn, role = job
        require(record["job"] == job and record["runner"] == runner, "schedule or runner")
        require(record["input"] == DATA[filename(case)][0], "dataset")
        require(record["rows"] == SIZES[case][TIERS.index(tier)], "size")
        require(record["identity"] == records[0]["identity"], "runtime or CPU changed")
        if role == "C":
            native.add(record["native"])
            require(
                re.fullmatch("[0-9a-f]{64}", record["native"]) and len(native) == 1,
                "native identity",
            )
        else:
            require(record["native"] is None, "stock loaded extension")
        key = "time.timedelta" if case == "cadence" else "time.datetime"
        reason = "" if case == "cadence" else ("aware" if case == "utc" else "naive")
        routes = [[key, "rust", reason, 1], [key + "_input", "rust", "", 1]]
        require(
            record["routes"] == (routes if role == "C" and turn == -1 else []),
            "missing or extra route",
        )
        out = record["output"]
        require(out == anchors.setdefault((case, tier), out), "output mismatch")
        require(
            out["scale"] == ("tt" if case == "cadence" else "utc")
            and out["format"] == "datetime"
            and len(out["jd"]) == 4
            and all(
                re.fullmatch("[0-9a-f]{64}", val)
                for val in [out["objects"], *(x[0] for x in out["jd"])]
            ),
            "output layout",
        )
        ns = record["ns"]
        require(
            set(ns) == set(STAGES)
            and all(type(t) is int and t > 0 for t in ns.values())
            and ns["export"] < ns["file_to_objects"]
            and ns["file_to_objects"] + ns["import"] == ns["roundtrip"],
            "timing",
        )
        require(type(record["peak_kib"]) is int and record["peak_kib"] > 0, "RSS")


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
                    median_ms=(med / 1e6).tolist(),
                    ratio=float(speed),
                    control=float(control),
                    control_ci=bounds[0].tolist(),
                    ratio_ci=bounds[1].tolist(),
                    qualifies=bool(stable and bounds[1, 0] >= 100),
                    peak_kib=[max(r["peak_kib"] for r in role) for role in by_role],
                )
            )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["download", "run", "worker", "audit"])
    parser.add_argument("--data", type=Path, default=Path("benchmark-results/inputs"))
    parser.add_argument("--output", type=Path, default=Path("benchmark-results/clocks.jsonl"))
    parser.add_argument("--cases", nargs="+", choices=SIZES, default=list(SIZES))
    parser.add_argument("--tiers", nargs="+", choices=TIERS, default=["smoke"])
    parser.add_argument("--cpu", type=int)
    parser.add_argument("--job", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.mode == "download":
        download(args.data)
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
