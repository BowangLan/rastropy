"""End-to-end masked photometry with matched PyArrow readers and a separate Rust reader."""

import argparse
import gc
import json
import os
import platform
import random
import resource
import subprocess
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import numpy as np

from . import masked_visits as original

ROOT = original.ROOT
ARCHIVE = ROOT / "docs/benchmarks/development273/jobs"
TIERS = original.TIERS
ARMS = ("stock", "control", "scoped", "reader")
RUST = ("scoped", "reader")
SEED = 2742026
ROUNDS = 12
FIELDS = ("hmjd", "mag", "magerr", "catflags")
PYTHON_FILES = (
    "_table_scope.py",
    "table/__init__.py",
    "table/grouped.py",
    "table/_parquet.py",
    "table/lightcurve.py",
    "stats/__init__.py",
)
BASE = [
    ["table.group_by", "rust", "", 1],
    *[["table.groups.aggregate", "rust", name, 1] for name in sorted(original.CALLS)],
]
ROUTES = {
    "stock": [],
    "control": [],
    "scoped": BASE,
    "reader": [*BASE, ["table.read_lightcurves", "rust", "masked", 1]],
}


def schedule(tier):
    yield from ((0, arm) for arm in ARMS)
    rng = random.Random(SEED + TIERS[tier])
    # Balanced Latin square. Every ordered pair occurs once as adjacent
    # treatments, and each arm occupies each position, within each block.
    for block in range(ROUNDS // 4):
        arms = rng.sample(ARMS, 4)
        for i, shift in enumerate(rng.sample(range(4), 4)):
            for j in (0, 1, 3, 2):
                yield 1 + 4 * block + i, arms[(j + shift) % 4]


def view(array, dtype):
    """Zero-copy numeric view for this pinned null-free catalog, including byte offset."""
    if array.null_count or array.type.bit_width != np.dtype(dtype).itemsize * 8:
        raise ValueError("unexpected DR24 physical schema")
    return np.frombuffer(
        array.buffers()[1], dtype, len(array), offset=array.offset * np.dtype(dtype).itemsize
    )


def projected(path, count):
    """Independent projected Arrow read. Decode the requested prefix once."""
    import pyarrow.parquet as pq
    from astropy.table import MaskedColumn, Table

    names = ["objectid", "nepochs", *[f"lightcurve.{k}" for k in FIELDS]]
    with pq.ParquetFile(path) as file:
        batch = next(
            file.iter_batches(batch_size=count, row_groups=[0], columns=names, use_threads=False)
        )
    if len(batch) != count or batch.column("lightcurve").null_count:
        raise ValueError("incomplete prefix")
    ids = view(batch.column("objectid"), "<i8")
    lengths = view(batch.column("nepochs"), "<i8")
    if lengths.min() < 1 or lengths.max() > 4096:
        raise ValueError("unexpected record size")
    obj = batch.column("lightcurve")
    arrays = []
    for k, dtype in zip(FIELDS, ("<f8", "<f4", "<f4", "<i4"), strict=True):
        leaf = obj.field(k)
        if leaf.null_count or not np.array_equal(np.diff(view(leaf.offsets, "<i4")), lengths):
            raise ValueError("inconsistent lists")
        arrays.append(view(leaf.flatten(), dtype))
    time_, mag, err, flags = arrays
    good = np.isfinite(time_) & np.isfinite(mag) & np.isfinite(err) & (err > 0) & (flags == 0)
    start = np.cumsum(lengths) - lengths
    keep = np.add.reduceat(good, start) >= 20
    slots = np.repeat(keep, lengths)
    t = Table(
        {
            "objectid": np.repeat(ids[keep], lengths[keep]),
            "mag": MaskedColumn(
                mag[slots],
                mask=~good[slots],
                unit="mag",
                description="PSF magnitude",
                meta={"release": 24},
                copy=False,
            ),
        },
        copy=False,
        meta={"survey": "ZTF DR24"},
    )
    return t, len(mag)


def masked_reader(path, count):
    from rastropy.table.lightcurve import read_lightcurves

    c = read_lightcurves(path, minimum=20, limit=count, masked=True)
    t = c.to_table(
        meta={"survey": "ZTF DR24"},
        unit="mag",
        description="PSF magnitude",
        column_meta={"release": 24},
    )
    return t, c.raw_visits


def worker(path, tier, arm):
    import astropy
    import pyarrow
    import pyarrow.parquet
    from astropy.stats import mad_std, sigma_clipped_stats
    from astropy.table import Table
    from astropy.table.groups import ColumnGroups, TableGroups

    assert mad_std and sigma_clipped_stats and pyarrow.parquet
    bindings = Table.group_by, TableGroups.aggregate, ColumnGroups.aggregate
    native = None
    if arm in RUST:
        import rastropy
        from rastropy import _native

        assert _native.build_info()["profile"] == "release"
        native = original.digest(_native.__file__)
        audit = rastropy.capture_dispatch()
    else:
        assert "rastropy" not in sys.modules
        audit = nullcontext()
    read = masked_reader if arm == "reader" else projected
    with warnings.catch_warnings(record=True) as messages, audit as dispatch:
        warnings.simplefilter("always")
        gc.collect()
        cpu = time.process_time_ns()
        start = time.perf_counter_ns()
        scope = rastropy.accelerate_tables(aggregate=True) if native else nullcontext()
        with scope:
            entered = time.perf_counter_ns()
            table, raw = read(path, TIERS[tier])
            loaded = time.perf_counter_ns()
            grouped = table.group_by("objectid")
            ready = time.perf_counter_ns()
            summaries = original.scatter_catalog(grouped.groups)
            end = time.perf_counter_ns()
            keep, selected = original.screen(*summaries)
        stop = time.perf_counter_ns()
        used = time.process_time_ns() - cpu
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if native:
        assert scope.restored and scope.aggregate_calls == 3 and scope.calls == 1
    else:
        assert "rastropy" not in sys.modules
    assert bindings == (Table.group_by, TableGroups.aggregate, ColumnGroups.aggregate)
    return dict(
        tier=tier,
        arm=arm,
        native=native,
        versions=[
            platform.python_version(),
            astropy.__version__,
            np.__version__,
            pyarrow.__version__,
        ],
        scientific=original.observe(table, raw, grouped, summaries, keep, selected),
        warnings=[[w.category.__name__, str(w.message)] for w in messages],
        dispatch=[] if not native else [[*k, v] for k, v in sorted(dispatch.items())],
        elapsed_ns=stop - start,
        setup_ns=entered - start,
        read_ns=loaded - entered,
        group_ns=ready - loaded,
        callbacks_ns=end - ready,
        select_ns=stop - end,
        cpu_ns=used,
        rss_kib=rss,
    )


def oracle(tier):
    with (ARCHIVE / f"{tier}.jsonl").open() as f:
        return json.loads(next(f))["scientific"]


def validate(row, reference, tier, index, arm, plan):
    if (row["tier"], row["index"], row["arm"]) != (tier, index, arm):
        raise ValueError("wrong trial or order")
    if row["native"] != (plan["native"] if arm in RUST else None):
        raise ValueError("binary mismatch")
    if row["dispatch"] != ROUTES[arm] or row["warnings"]:
        raise ValueError("dispatch mismatch or warning")
    if row["scientific"] != reference or row["versions"] != plan["versions"]:
        raise ValueError("observation or version drift")
    spans = [row[f"{k}_ns"] for k in ("setup", "read", "group", "callbacks", "select")]
    if not all(
        type(v) is int and v > 0 for v in (*spans, row["elapsed_ns"], row["cpu_ns"], row["rss_kib"])
    ):
        raise ValueError("invalid observation")
    if sum(spans) != row["elapsed_ns"]:
        raise ValueError("clock mismatch")


def run(args):
    import astropy
    import pyarrow

    path = args.catalog.resolve()
    install = args.install.resolve()
    if original.digest(path) != original.PINNED_REFERENCE["sha256"]:
        raise ValueError("wrong DR24 catalog")
    (cpu,) = os.sched_getaffinity(0)
    env = dict(
        os.environ, PYTHONHASHSEED="0", PYTHONPATH="", **dict.fromkeys(original.THREADS, "1")
    )
    binary = next((install / "rastropy").glob("_native*.so"))
    files = {name: original.digest(install / "rastropy" / name) for name in PYTHON_FILES}
    if any(original.digest(ROOT / "src/rastropy" / k) != v for k, v in files.items()):
        raise ValueError("wheel and checkout differ")
    if len(set(args.tiers)) != len(args.tiers):
        raise ValueError("repeated size")
    plan = dict(
        source=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        native=original.digest(binary),
        python_sources=files,
        driver=original.digest(__file__),
        pipeline=original.digest(original.__file__),
        tile=original.PINNED_REFERENCE["sha256"],
        tiers=args.tiers,
        cpu=cpu,
        seed=SEED,
        rounds=ROUNDS,
        versions=[
            platform.python_version(),
            astropy.__version__,
            np.__version__,
            pyarrow.__version__,
        ],
    )
    args.output.mkdir(parents=True)
    (args.output / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
    for tier in args.tiers:
        reference = oracle(tier)
        with (args.output / f"{tier}.jsonl").open("x") as stream:
            for i, arm in schedule(tier):
                command = [
                    sys.executable,
                    "-B",
                    "-m",
                    __spec__.name,
                    "worker",
                    str(path),
                    tier,
                    arm,
                ]
                settings = dict(env, PYTHONPATH=str(install)) if arm in RUST else env
                data = subprocess.check_output(command, cwd=ROOT, text=True, env=settings)
                row = dict(index=i, **json.loads(data))
                stream.write(json.dumps(row, separators=(",", ":")) + "\n")
                stream.flush()
                validate(row, reference, tier, i, arm, plan)
                print(tier, i, arm, round(row["elapsed_ns"] / 1e9, 4), flush=True)
    if (
        original.digest(path) != plan["tile"]
        or original.digest(binary) != plan["native"]
        or original.digest(__file__) != plan["driver"]
        or original.digest(original.__file__) != plan["pipeline"]
    ):
        raise ValueError("input changed")


def main():
    if not __debug__:
        raise RuntimeError("assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    child = sub.add_parser("worker")
    child.add_argument("catalog", type=Path)
    child.add_argument("tier", choices=TIERS)
    child.add_argument("arm", choices=ARMS)
    job = sub.add_parser("run")
    job.add_argument("catalog", type=Path)
    job.add_argument("install", type=Path)
    job.add_argument("output", type=Path)
    job.add_argument("--tiers", nargs="+", choices=TIERS, default=list(TIERS))
    args = parser.parse_args()
    if args.command == "worker":
        print(json.dumps(worker(args.catalog, args.tier, args.arm)))
    else:
        run(args)


if __name__ == "__main__":
    main()
