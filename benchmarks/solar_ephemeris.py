"""Confirm file-to-QTable solar coordinates on a separate NEOWISE partition."""

import argparse
import gc
import itertools
import json
import multiprocessing
import os
import platform
import random
import resource
import sys
import urllib.request
import warnings
from contextlib import nullcontext
from pathlib import Path
from time import perf_counter_ns

from benchmarks import observing as obs
from benchmarks import observing_schedule as snapshots
from benchmarks import time_text
from benchmarks.time_objects import require, sha

NAME = "neowise-y1-k5-1.parquet"
URL = obs.DATA[obs.WISE][1].replace("healpix_k5=0/", "healpix_k5=1/")
INPUT = "43df54dd7fc125f4f480fb55ac9325f9a7a7838590cfd05942b5049a198d79af"
N = 65536
BLOCKS = 10
SEED = 262117
COLUMNS = ["time", "sun_ra", "sun_dec", "sun_distance"]


def jobs():
    rng = random.Random(SEED)
    orders = ["".join(p) for p in itertools.permutations("ABC")]
    schedule = [[-1, k] for k in "ABC"]
    for block in range(BLOCKS):
        rng.shuffle(orders)
        for i, order in enumerate(orders):
            schedule.extend([[6 * block + i, k] for k in order])
    return schedule


def trial(path, n, sun, scope):
    import numpy as np
    import pyarrow.parquet as pq
    from astropy.table import QTable
    from astropy.time import Time

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        start = perf_counter_ns()
        with scope():
            with pq.ParquetFile(path) as f:
                batch = next(f.iter_batches(batch_size=n, columns=["mjd"], use_threads=False))
                epochs = batch.column(0).to_numpy()
            clock = Time(epochs, scale="utc", format="mjd", precision=6)
            coords = sun(clock)
            table = QTable([clock, coords.ra, coords.dec, coords.distance], names=COLUMNS)
        ns = perf_counter_ns() - start
    require(len(table) == n and np.isfinite(epochs).all(), "row count or finite times")
    state = dict(
        rows=len(table),
        epochs=len(np.unique(epochs)),
        table=type(table).__name__,
        names=table.colnames,
        meta=table.meta,
        input=snapshots.array(epochs),
        time=time_text.clock_state(table["time"]),
        original=time_text.clock_state(clock),
        scale=time_text.clock_state(clock.tdb),
        obstime=snapshots.encode(coords.obstime),
        columns=[snapshots.array(table[k]) for k in COLUMNS[1:]],
        warnings=[[w.category.__name__, str(w.message)] for w in caught],
    )
    return ns, state


def process(channel, path, cpu, role):
    import astropy
    import erfa
    import numpy as np
    import pyarrow
    from astropy.coordinates import get_sun
    from astropy.time import Time
    from astropy.utils import iers

    require(
        os.sched_getaffinity(0) == {cpu}
        and all(os.environ.get(k) == v for k, v in obs.ENV.items()),
        "isolation",
    )
    require(sha(path) == INPUT, "input")
    iers.conf.auto_download = False
    iers.IERS_Auto.open()
    scale = Time._set_scale
    source = snapshots.digest([sha(__file__), obs.code()])
    identity = [
        platform.python_version(),
        platform.machine(),
        platform.release(),
        cpu,
        astropy.__version__,
        np.__version__,
        erfa.__version__,
        pyarrow.__version__,
    ]
    native = None
    scope = capture = nullcontext
    if role == "C":
        import rastropy
        from rastropy import _native
        from rastropy.coordinates import get_sun as direct

        get_sun = direct
        native = sha(_native.__file__)
        scope = rastropy.accelerate_time_scales
        capture = rastropy.capture_dispatch
    trial(path, 1024, get_sun, scope)
    channel.send("ready")
    while (turn := channel.recv()) is not None:
        gc.collect()
        with (capture if turn == -1 else nullcontext)() as calls:
            ns, state = trial(path, N, get_sun, scope)
        require(
            scale is Time._set_scale and (role == "C" or "rastropy" not in sys.modules),
            "leaked binding",
        )
        channel.send(
            dict(
                job=[turn, role],
                ns=ns,
                output=state,
                native=native,
                source=source,
                input=INPUT,
                identity=identity,
                routes=sorted([*key, count] for key, count in (calls or {}).items()),
                peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            )
        )


def validate(rows, complete=True):
    schedule = jobs()
    require(
        0 < len(rows) <= len(schedule) and (not complete or len(rows) == len(schedule)),
        "incomplete",
    )
    source = snapshots.digest([sha(__file__), obs.code()])
    first = rows[0]["output"]
    require(
        (first["rows"], first["epochs"], first["names"], first["table"])
        == (N, 117, COLUMNS, "QTable")
        and not first["warnings"]
        and not first["meta"],
        "table",
    )
    require(
        [x[1] for x in first["columns"]] == ["deg", "deg", "AU"]
        and all(x[3] == [N] and obs.valid_hash(x[-1]) for x in first["columns"]),
        "columns",
    )
    for field in ("time", "original", "scale"):
        item = first[field]
        require(
            item["state"][0] == ("tdb" if field == "scale" else "utc")
            and len(item["jd"]) == 2
            and all(x[2] == [N] and obs.valid_hash(x[0]) for x in item["jd"]),
            "date words",
        )
    native = set()
    for row, job in zip(rows, schedule[: len(rows)], strict=True):
        require(row["job"] == job and row["identity"] == rows[0]["identity"], "schedule or runtime")
        require(row["source"] == source and row["input"] == INPUT, "source or input")
        require(row["output"] == first, "output")
        require(all(type(x) is int and x > 0 for x in (row["ns"], row["peak_kib"])), "time or RSS")
        if job[1] == "C":
            native.add(row["native"])
            require(obs.valid_hash(row["native"]) and len(native) == 1, "native")
        else:
            require(row["native"] is None, "stock")
        if job == [-1, "C"]:
            require(
                ["coordinates.get_sun", "rust", "distinct TDB dates", 1] in row["routes"]
                and ["time.scale", "rust", "utctdb", 1] in row["routes"],
                "missing dispatch",
            )
        else:
            require(row["routes"] == [], "timing instrumentation")


def summary(rows):
    import numpy as np

    validate(rows)
    roles = [[r for r in rows if r["job"][1] == k and r["job"][0] >= 0] for k in "ABC"]
    data = np.array([[r["ns"] for r in group] for group in roles])
    med = np.median(data, axis=1)
    rng = np.random.default_rng(SEED)
    # All three implementations use the identical paired indices in each draw.
    estimates = []
    for _ in range(100):
        indices = rng.integers(0, data.shape[1], (1000, data.shape[1]))
        a, b, c = np.median(data[:, indices], axis=2)
        estimates.append(np.stack((a / b, a / c, b / c), axis=1))
    bounds = np.quantile(np.concatenate(estimates), [0.025, 0.975], axis=0).T
    stable = bool(bounds[0, 0] >= 0.95 and bounds[0, 1] <= 1.05)
    return dict(
        rows=N,
        epochs=117,
        rounds=int(data.shape[1]),
        workers=3,
        median_ms=(med / 1e6).tolist(),
        peak_kib=[max(r["peak_kib"] for r in group) for group in roles],
        intervals=dict(zip(["AB", "AC", "BC"], bounds.tolist(), strict=True)),
        ratios=dict(AB=med[0] / med[1], AC=med[0] / med[2], BC=med[1] / med[2]),
        stable=stable,
        passes=bool(stable and bounds[1:, 0].min() >= 100),
    )


def receive(pipe):
    require(pipe.poll(240), "worker timeout")
    return pipe.recv()


def run(path, output, cpu):
    require(cpu in os.sched_getaffinity(0) and sha(path) == INPUT, "CPU or input")
    os.sched_setaffinity(0, {cpu})
    os.environ.update(obs.ENV)
    ctx = multiprocessing.get_context("spawn")
    workers = {}
    records = []
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x") as stream:
        try:
            for role in "ABC":
                main, child = ctx.Pipe()
                worker = ctx.Process(target=process, args=(child, path, cpu, role))
                worker.start()
                child.close()
                workers[role] = (main, worker)
                require(receive(main) == "ready", "startup")
            for turn, role in jobs():
                pipe = workers[role][0]
                pipe.send(turn)
                row = receive(pipe)
                stream.write(json.dumps(row, sort_keys=True) + "\n")
                stream.flush()
                os.fsync(stream.fileno())
                records.append(row)
                validate(records, complete=False)
                print(turn, role, row["ns"] / 1e9, file=sys.stderr, flush=True)
            for pipe, worker in workers.values():
                pipe.send(None)
                worker.join(60)
                require(worker.exitcode == 0, "shutdown")
        finally:
            for pipe, worker in workers.values():
                pipe.close()
                if worker.is_alive():
                    worker.terminate()
                    worker.join(10)
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("fetch", "run", "audit"))
    parser.add_argument("--cpu", type=int)
    parser.add_argument("--data", type=Path, default=Path("benchmark-results/inputs"))
    parser.add_argument(
        "--output", type=Path, default=Path("benchmark-results/solar-ephemeris.jsonl")
    )
    args = parser.parse_args()
    path = args.data / NAME
    if args.mode == "fetch":
        args.data.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            tmp = path.with_suffix(".part")
            with urllib.request.urlopen(URL, timeout=300) as stream, tmp.open("xb") as out:
                while chunk := stream.read(1 << 20):
                    out.write(chunk)
            require(sha(tmp) == INPUT, "download")
            tmp.rename(path)
        require(sha(path) == INPUT, "file")
        return
    if args.mode == "run":
        records = run(path, args.output, args.cpu)
    else:
        records = list(map(json.loads, args.output.read_text().splitlines()))
    print(json.dumps(summary(records), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
