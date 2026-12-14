"""One preregistered adaptive energy histogram on held-out Fermi LAT rows."""

import argparse
import json
import os
import platform
import resource
import subprocess
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

from benchmarks import photon_blocks as primary
from benchmarks.time_objects import DATA, FERMI, ROUNDS, THREADS, require, sha

START = 3_000_000
SIZE = 16_384
CYCLES = 12
SEED = 20261214
SAMPLES = 65_536
EXPECTED = [["stats.bayesian_blocks", "rust", "", 1]]
SOURCE = Path(__file__).resolve()


def plan():
    yield [-1, "A"]
    yield [-1, "C"]
    for turn, roles in enumerate(ROUNDS * CYCLES):
        for role in roles:
            yield [turn, role]


def code():
    return [sha(SOURCE), *primary.code()]


def measure(path, scope, start=START, n=SIZE):
    import numpy as np
    from astropy import units as u
    from astropy.io import fits
    from astropy.stats import histogram
    from astropy.table import QTable

    cpu = time.process_time_ns()
    begin = time.perf_counter_ns()
    with scope():
        with fits.open(path, memmap=True) as hdus:
            hdu = hdus["EVENTS"]
            header = hdu.header
            require((header["TTYPE1"], header["TUNIT1"]) == ("ENERGY", "MeV"), "unit")
            require(start >= 0 and len(hdu.data) >= start + n, "extent")
            data = hdu.data["ENERGY"][start : start + n].copy()
        counts, edges = histogram(data, bins="blocks")
        table = QTable(
            {
                "lo": edges[:-1] * u.MeV,
                "hi": edges[1:] * u.MeV,
                "counts": counts * u.ct,
                "density": counts / np.diff(edges) * (u.ct / u.MeV),
            }
        )
    ns = time.perf_counter_ns() - begin
    cpu = time.process_time_ns() - cpu
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    require(int(counts.sum()) == n and (np.diff(edges) > 0).all(), "conservation")
    return dict(
        ns=ns,
        cpu_ns=cpu,
        peak_kib=peak,
        output=dict(
            events=n,
            points=len(data),
            unique=len(np.unique(data)),
            blocks=len(counts),
            input=primary.array(data),
            weights=None,
            edges=primary.array(edges),
            counts=primary.array(counts),
            table_class=type(table).__qualname__,
            columns=[
                [k, type(v).__qualname__, str(v.unit), primary.array(v.value)]
                for k, v in table.columns.items()
            ],
        ),
    )


def worker(path, job):
    import astropy
    import numpy as np
    from astropy.stats import Events, histogram
    from astropy.utils import iers

    digest = sha(path)
    require(digest == DATA[FERMI][0], "file")
    turn, role = job
    affinity = os.sched_getaffinity(0)
    require(
        len(affinity) == 1
        and all(os.environ.get(k) == "1" for k in THREADS)
        and os.environ.get("PYTHONHASHSEED") == "0",
        "environment",
    )
    saved = Events.fit
    iers.conf.auto_download = False
    scope = capture = nullcontext
    build = None
    if role == "C":
        import rastropy as r
        from rastropy import _native
        from rastropy.stats import _events

        scope = r.accelerate_bayesian_blocks
        capture = r.capture_dispatch if turn < 0 else nullcontext
        build = [sha(v.__file__) for v in (_native, r, _events)]
    with warnings.catch_warnings(record=True) as seen:
        warnings.simplefilter("always")
        measure(path, scope, 0, 512)
        with capture() as calls:
            result = measure(path, scope)
    require(not seen, [str(w.message) for w in seen])
    require(Events.fit is saved and astropy.stats.histogram is histogram, "restoration")
    require(("rastropy" in sys.modules) == (role == "C"), "imports")
    return dict(
        job=job,
        file=digest,
        start=START,
        rows=SIZE,
        build=build,
        runner=code(),
        runtime=[
            platform.python_version(),
            astropy.__version__,
            np.__version__,
            platform.machine(),
            next(iter(affinity)),
        ],
        dispatch=sorted([*k, v] for k, v in (calls or {}).items()),
        **result,
    )


def validate(rows, complete=True):
    jobs = list(plan())
    require(0 < len(rows) <= len(jobs) and (not complete or len(rows) == len(jobs)), "schedule")
    source = code()
    builds = set()
    for item, job in zip(rows, jobs[: len(rows)], strict=True):
        require(item["job"] == job, "order")
        require(item["file"] == DATA[FERMI][0] and item["runner"] == source, "source")
        require([item["start"], item["rows"]] == [START, SIZE], "slice")
        runtime = item["runtime"]
        require(
            runtime == rows[0]["runtime"]
            and len(runtime) == 5
            and runtime[1:4] == ["7.2.4", "2.5.5", "x86_64"]
            and type(runtime[4]) is int
            and runtime[4] >= 0,
            "runtime",
        )
        build = item["build"]
        if job[1] == "C":
            require(
                isinstance(build, list)
                and len(build) == 3
                and all(primary.HEX.fullmatch(k) for k in build),
                "build",
            )
            builds.add(tuple(build))
            require(len(builds) == 1, "drift")
        else:
            require(build is None, "reference")
        require(item["dispatch"] == (EXPECTED if job == [-1, "C"] else []), "dispatch")
        require(
            all(type(item[k]) is int and item[k] > 0 for k in ("ns", "cpu_ns", "peak_kib")),
            "resources",
        )
        primary.check_output(item["output"], "spectrum", SIZE)
        require(item["output"] == rows[0]["output"], "observations")


def estimate(values):
    """Preserve all three measurements and the six orders in a resampled cycle."""
    import numpy as np

    ns = np.asarray(values, dtype=np.float64)
    require(
        ns.shape == (CYCLES * len(ROUNDS), 3) and np.isfinite(ns).all() and np.all(ns > 0), "times"
    )
    median = np.median(ns, axis=0)
    cycles = ns.reshape(CYCLES, len(ROUNDS), 3)
    rng = np.random.Generator(np.random.PCG64(SEED))
    ratios = []
    for _ in range(SAMPLES // 1024):
        draw = rng.integers(0, CYCLES, size=(1024, CYCLES))
        samples = np.median(cycles[draw], axis=(1, 2))
        ratios.append(samples[:, [0]] / samples[:, [2, 1]])
    speed_ci, stock_ci = np.quantile(np.vstack(ratios), [0.025, 0.975], axis=0, method="linear").T
    stable = stock_ci[0] >= 0.95 and stock_ci[1] <= 1.05
    return dict(
        median_ms=(median / 1e6).tolist(),
        ratio=float(median[0] / median[2]),
        ratio_ci=speed_ci.tolist(),
        control=float(median[0] / median[1]),
        control_ci=stock_ci.tolist(),
        stable=bool(stable),
        qualifies=bool(stable and speed_ci[0] >= 100),
    )


def audit(rows):
    validate(rows)
    times = {tuple(row["job"]): row["ns"] for row in rows}
    rounds = CYCLES * len(ROUNDS)
    values = [[times[turn, role] for role in "ABC"] for turn in range(rounds)]
    obs = rows[0]["output"]
    return dict(
        rounds=rounds,
        cycles=CYCLES,
        seed=SEED,
        resamples=SAMPLES,
        start=START,
        events=SIZE,
        unique=obs["unique"],
        blocks=obs["blocks"],
        peak_kib=[max(row["peak_kib"] for row in rows[2:] if row["job"][1] == r) for r in "ABC"],
        **estimate(values),
    )


def run(path, output, cpu):
    require(cpu in os.sched_getaffinity(0), "CPU")
    output.parent.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, **dict.fromkeys(THREADS, "1"), "PYTHONHASHSEED": "0"}
    rows = []
    with output.open("x") as stream:
        for job in plan():
            cmd = [
                "taskset",
                "-c",
                str(cpu),
                sys.executable,
                "-B",
                "-m",
                "benchmarks.photon_confirmation",
                "worker",
                "--file",
                str(path),
                "--job",
                json.dumps(job),
            ]
            row = json.loads(subprocess.check_output(cmd, env=env, timeout=3600))
            stream.write(json.dumps(row, sort_keys=True) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
            rows.append(row)
            validate(rows, complete=False)
            print(len(rows), *job, flush=True)
    validate(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["worker", "run", "audit"])
    parser.add_argument("--output", type=Path)
    parser.add_argument("--file", type=Path, default=Path("benchmark-results/inputs") / FERMI)
    parser.add_argument("--cpu", type=int, default=1)
    parser.add_argument("--job", type=json.loads)
    args = parser.parse_args()
    if args.mode == "worker":
        require(args.job in list(plan()), "job")
        print(json.dumps(worker(args.file, args.job)))
    elif args.output is None:
        parser.error("supply --output")
    elif args.mode == "run":
        run(args.file, args.output, args.cpu)
    else:
        print(
            json.dumps(audit(list(map(json.loads, args.output.read_text().splitlines()))), indent=2)
        )


if __name__ == "__main__":
    main()
