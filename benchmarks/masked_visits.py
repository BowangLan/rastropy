"""Quality-masked photometry on ZTF DR24 with original Astropy tables."""

import argparse
import gc
import hashlib
import itertools
import json
import os
import platform
import random
import resource
import subprocess
import sys
import time
import warnings
from contextlib import closing, nullcontext
from pathlib import Path

import numpy as np

from .ztf import PINNED_REFERENCE, iter_ztf_batches

TIERS = {"medium": 4096, "large": 24576, "super": 131072}
ARMS = ("stock", "control", "rust")
REPETITIONS = 9
SEED = 20261223
THREADS = (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "RAYON_NUM_THREADS",
)
CALLS = ("std", "mad_std", "sigma_clipped_stats")
ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with open(path, "rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def schedule(tier):
    """A correctness pass, then every arm once in each slot in each three rounds."""
    yield from ((0, arm) for arm in ARMS)
    rng = random.Random(SEED + TIERS[tier])
    for block in range(REPETITIONS // 3):
        order = rng.sample(ARMS, len(ARMS))
        for i, k in enumerate(rng.sample(range(3), 3)):
            for arm in order[k:] + order[:k]:
                yield block * 3 + i + 1, arm


def select(arrays):
    rows = arrays["object_row"]
    valid = arrays["valid"]
    good = np.bincount(rows[valid], minlength=rows.max() + 1)
    keep = good[rows] >= 20
    return arrays["objectid"][keep], arrays["mag"][keep], ~valid[keep]


def load_visits(path, count):
    """Take complete object lists in file order, retaining every slot of eligible sources."""
    from astropy.table import MaskedColumn, Table

    size = min(65536, count)
    if count < 1 or count % size:
        raise ValueError("object prefix must be a positive multiple of its batch size")
    blocks = []
    raw = 0
    with closing(iter_ztf_batches(path, row_groups=[0], batch_objects=size)) as batches:
        for batch in itertools.islice(batches, count // size):
            if batch.metadata["object_rows"] != size:
                raise ValueError("short batch")
            raw += batch.metadata["raw_observations"]
            blocks.append(select(batch.arrays))
    if len(blocks) * size != count:
        raise ValueError("incomplete prefix")
    ids, mag, missing = (np.concatenate(parts) for parts in zip(*blocks, strict=True))
    visits = Table(
        {
            "objectid": ids,
            "mag": MaskedColumn(
                mag,
                mask=missing,
                unit="mag",
                description="PSF magnitude",
                meta={"release": 24},
                copy=False,
            ),
        },
        copy=False,
        meta={"survey": "ZTF DR24"},
    )
    return visits, raw


def scatter_catalog(groups):
    """Unmodified callback syntax. Use three spread estimates in the selection."""
    from astropy.stats import mad_std, sigma_clipped_stats

    raw = groups.aggregate(np.std)
    robust = groups.aggregate(mad_std)
    clipped = groups.aggregate(sigma_clipped_stats)
    return raw, robust, clipped


def screen(raw, robust, clipped):
    mean, median, sigma = clipped["mag"].T
    keep = (sigma >= 0.10) & (robust["mag"] >= 0.10) & (raw["mag"] <= 2.0 * sigma)
    catalog = raw[keep]
    catalog.rename_column("mag", "std")
    catalog["mad_std"] = robust["mag"][keep]
    catalog["mean"] = mean[keep]
    catalog["median"] = median[keep]
    catalog["clipped_std"] = sigma[keep]
    return keep, catalog


def array(h, x):
    a = np.asarray(x)
    if a.dtype.hasobject:
        raise ValueError("object array")
    h.update(repr((type(x), a.dtype.str, a.shape, a.strides, a.flags.num, type(a.base))).encode())
    h.update(np.ascontiguousarray(a).view("u1"))


def state(t):
    """Include hidden payloads as well as visible values and units."""
    from astropy.table import MaskedColumn

    h = hashlib.sha256()
    h.update(repr((type(t), t.meta, t.masked, t.colnames)).encode())
    for c in t.itercols():
        h.update(repr((c.name, c.description, c.format, str(c.unit), c.meta)).encode())
        array(h, c)
        if isinstance(c, MaskedColumn):
            array(h, c.mask)
            h.update(np.asarray(c.fill_value).tobytes())
    return h.hexdigest()


def observe(visits, raw, grouped, summaries, keep, selected):
    ids = grouped["objectid"]
    keys = grouped.groups.keys
    b = grouped.groups.indices
    if any(not np.array_equal(keys["objectid"], s["objectid"]) for s in summaries):
        raise ValueError("keys changed")
    if not np.array_equal(ids[b[:-1]], keys["objectid"]):
        raise ValueError("misaligned groups")
    if not np.array_equal(keys["objectid"][keep], selected["objectid"]):
        raise ValueError("incorrect selection")
    h = hashlib.sha256()
    array(h, b)
    array(h, keep)
    array(h, keep.mask)
    for item in [grouped, *summaries, selected]:
        for c in item.itercols():
            if np.shares_memory(c, visits["mag"]):
                raise ValueError("unexpected input sharing")
    return dict(
        raw=raw,
        visits=len(visits),
        masked=int(visits["mag"].mask.sum()),
        sources=len(keys),
        selected=len(selected),
        input=state(visits),
        grouped=state(grouped),
        keys=state(keys),
        indices_and_cut=h.hexdigest(),
        output=state(selected),
        summaries={name: state(t) for name, t in zip(CALLS, summaries, strict=True)},
    )


def worker(path, tier, arm):
    import astropy
    import pyarrow
    from astropy.stats import mad_std, sigma_clipped_stats
    from astropy.table import Table
    from astropy.table.groups import ColumnGroups, TableGroups

    from .ztf import _arrow

    _arrow()
    assert mad_std and sigma_clipped_stats
    bindings = Table.group_by, TableGroups.aggregate, ColumnGroups.aggregate
    native = None
    if arm == "rust":
        import rastropy
        from rastropy import _native

        assert _native.build_info()["profile"] == "release"
        native = digest(_native.__file__)
        audit = rastropy.capture_dispatch()
    else:
        assert "rastropy" not in sys.modules
        audit = nullcontext()
    with warnings.catch_warnings(record=True) as messages, audit as routes:
        warnings.simplefilter("always")
        gc.collect()
        cpu = time.process_time_ns()
        start = time.perf_counter_ns()
        scope = rastropy.accelerate_tables(aggregate=True) if native else nullcontext()
        with scope:
            visits, raw = load_visits(path, TIERS[tier])
            loaded = time.perf_counter_ns()
            grouped = visits.group_by("objectid")
            ready = time.perf_counter_ns()
            summaries = scatter_catalog(grouped.groups)
            end = time.perf_counter_ns()
            keep, selected = screen(*summaries)
        stop = time.perf_counter_ns()
        used = time.process_time_ns() - cpu
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if native:
        assert scope.restored and scope.aggregate_calls == 3
        assert all(routes["table.groups.aggregate", "rust", k] == 1 for k in CALLS)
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
        scientific=observe(visits, raw, grouped, summaries, keep, selected),
        warnings=[[w.category.__name__, str(w.message)] for w in messages],
        dispatch=[] if not native else [[*k, v] for k, v in sorted(routes.items())],
        elapsed_ns=stop - start,
        catalog_ns=stop - loaded,
        callbacks_ns=end - ready,
        cpu_ns=used,
        rss_kib=rss,
    )


def validate(row, ref, tier, index, arm, native):
    if (row["tier"], row["index"], row["arm"]) != (tier, index, arm):
        raise ValueError("wrong case or order")
    if row["native"] != (native if arm == "rust" else None):
        raise ValueError("wrong binary")
    if any(row[k] != ref[k] for k in ("scientific", "warnings", "versions")):
        raise ValueError("observation drift")
    if row["warnings"]:
        raise ValueError("unexpected survey warning")
    if not (
        row["elapsed_ns"] > row["catalog_ns"] > row["callbacks_ns"] > 0
        and min(row["cpu_ns"], row["rss_kib"]) > 0
    ):
        raise ValueError("missing measurement")
    calls = [tuple(x) for x in row["dispatch"] if x[0] == "table.groups.aggregate"]
    if arm == "rust":
        expected = [("table.groups.aggregate", "rust", k, 1) for k in CALLS]
        if sorted(calls) != sorted(expected) or not native:
            raise ValueError("missing native callback")
    elif row["dispatch"]:
        raise ValueError("reference used scope")


def run(args):
    path = args.catalog.resolve()
    if digest(path) != PINNED_REFERENCE["sha256"]:
        raise ValueError("wrong DR24 catalog")
    (cpu,) = os.sched_getaffinity(0)
    env = dict(os.environ, PYTHONHASHSEED="0", PYTHONPATH="", **dict.fromkeys(THREADS, "1"))
    install = args.install.resolve()
    native = digest(next((install / "rastropy").glob("_native*.so")))
    package = ("_table_scope.py", "table/grouped.py", "table/__init__.py", "stats/__init__.py")
    files = {k: digest(install / "rastropy" / k) for k in package}
    if any(digest(ROOT / "src/rastropy" / k) != value for k, value in files.items()):
        raise ValueError("installed Python code differs from checkout")
    if not args.tiers or len(set(args.tiers)) != len(args.tiers):
        raise ValueError("expected distinct survey tiers")
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    plan = dict(
        tiers=args.tiers,
        seed=SEED,
        cpu=cpu,
        native=native,
        python_sources=files,
        source=revision,
        data=PINNED_REFERENCE["sha256"],
        driver=digest(__file__),
        reader=digest(ROOT / "benchmarks/ztf.py"),
    )
    args.output.mkdir(parents=True)
    (args.output / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
    for tier in args.tiers:
        ref = None
        with (args.output / f"{tier}.jsonl").open("x") as stream:
            for index, arm in schedule(tier):
                command = [
                    sys.executable,
                    "-B",
                    "-m",
                    "benchmarks.masked_visits",
                    "worker",
                    str(path),
                    tier,
                    arm,
                ]
                settings = env if arm != "rust" else dict(env, PYTHONPATH=str(install))
                result = subprocess.check_output(command, cwd=ROOT, env=settings, text=True)
                row = dict(index=index, **json.loads(result))
                stream.write(json.dumps(row, separators=(",", ":")) + "\n")
                stream.flush()
                if ref is None:
                    ref = row
                validate(row, ref, tier, index, arm, native)
                print(tier, index, arm, round(row["elapsed_ns"] / 1e9, 4), flush=True)
    if digest(path) != plan["data"] or digest(__file__) != plan["driver"]:
        raise ValueError("input changed")


def main():
    if not __debug__:
        raise RuntimeError("assertions required")
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(required=True, dest="command")
    job = subs.add_parser("worker")
    job.add_argument("catalog", type=Path)
    job.add_argument("tier", choices=TIERS)
    job.add_argument("arm", choices=ARMS)
    driver = subs.add_parser("run")
    driver.add_argument("catalog", type=Path)
    driver.add_argument("install", type=Path)
    driver.add_argument("output", type=Path)
    driver.add_argument("--tiers", nargs="+", choices=TIERS, default=list(TIERS))
    args = parser.parse_args()
    if args.command == "worker":
        print(json.dumps(worker(args.catalog, args.tier, args.arm)))
    else:
        run(args)


if __name__ == "__main__":
    main()
