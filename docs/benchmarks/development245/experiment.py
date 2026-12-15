"""ZTF DR24 in-memory ordering and five-column row materialization."""

import gc
import hashlib
import json
import os
import platform
import resource
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from astropy.table import Table

from benchmarks import ztf

HERE = Path(__file__).resolve().parent
ORDERS = ("ABDC", "BCAD", "CDBA", "DACB") * 2
SIZES = {"medium": (8192, 144957), "large": (131072, 2483883), "super": (899259, 18700759)}
VISIT = dict(objectid="i8", hmjd="f8", mag="f4", magerr="f4", catflags="i4")
CATALOG = ("fieldid", "rcid", "filterid", "nepochs", "objectid")
SKY = ("fieldid", "objra", "objectid", "objdec", "nepochs")
TIERS = (*SIZES, "detector", "sky")
OLD = Table.argsort
CLOCK = time.perf_counter_ns


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def stamp(array):
    view = np.asarray(array)
    assert view.flags.c_contiguous
    return [view.dtype.str, len(view), hashlib.sha256(memoryview(view).cast("B")).hexdigest()]


def snapshot(t):
    assert not t.masked and not t.indices and t.primary_key is None and not t.meta
    assert all(
        type(c) is astropy.table.Column
        and c.name == k
        and c.unit is None
        and not c.meta
        and c.description is None
        for k, c in t.columns.items()
    )
    return [[k, *stamp(v)] for k, v in t.columns.items()]


def prepare(src, tier):
    if tier in SIZES:
        objects, n = SIZES[tier]
        arrays = {k: np.empty(n, dtype=dt) for k, dt in VISIT.items()}
        pos = 0
        groups = None if tier == "super" else [0]
        for batch in ztf.iter_ztf_batches(src, groups, batch_objects=min(objects, 65536)):
            stop = pos + len(batch.arrays["hmjd"])
            for key in arrays:
                arrays[key][pos:stop] = batch.arrays[key]
            pos = stop
            if tier == "medium":
                assert batch.metadata["object_rows"] == objects
                break
        assert pos == n
        keys = list(VISIT)[:2]
        kind = None
    else:
        cols = CATALOG if tier == "detector" else SKY
        observed = pq.read_table(src, columns=list(cols), use_threads=False, pre_buffer=False)
        assert observed.num_rows == 899259
        arrays = {k: np.array(observed[k]) for k in cols}
        keys = list(cols)[: 4 if tier == "detector" else 3]
        kind = "stable" if tier == "detector" else None
    for a in arrays.values():
        a.flags.writeable = False
    return arrays, keys, kind


def oracle(arrays, keys, tier):
    if tier in SIZES:
        # Independent derivation from whole object boundaries. Check the
        # assumptions on the entire slice before expanding its permutation.
        ids, times = arrays["objectid"], arrays["hmjd"]
        changes = ids[1:] != ids[:-1]
        assert np.all(np.isfinite(times)) and np.all(changes | (times[1:] > times[:-1]))
        starts = np.r_[0, 1 + np.flatnonzero(changes)]
        labels = ids[starts]
        sort = np.argsort(labels, kind="stable")
        assert len(starts) == SIZES[tier][0] and np.all(np.diff(labels[sort]) > 0)
        lengths = np.diff(np.r_[starts, len(ids)])[sort]
        result = np.repeat(starts[sort] - (lengths.cumsum() - lengths), lengths)
        # Avoid allocating another 150 MB range on the largest data.
        for i in range(0, len(result), 1_000_000):
            piece = result[i : i + 1_000_000]
            piece += np.arange(i, i + len(piece))
    else:
        fields = [arrays[name].tolist() for name in keys]
        if tier == "sky":
            assert np.isfinite(arrays["objra"]).all()
            assert len(set(fields[-1])) == len(fields[-1])
        result = np.array(
            sorted(range(len(fields[0])), key=lambda i: tuple(a[i] for a in fields)), dtype=np.intp
        )
    return {"order": stamp(result), "rows": [[k, *stamp(a[result])] for k, a in arrays.items()]}


def one(table, keys, kind, role, turn, stage, rt, truth, source):
    assert Table.argsort is OLD
    gc.collect()
    track = role == "D" and turn < 0
    with (
        warnings.catch_warnings(record=True) as seen,
        rt.capture_dispatch() if track else nullcontext() as calls,
    ):
        warnings.simplefilter("always")
        before = time.process_time_ns()
        start = CLOCK()
        if role == "C":
            order = np.lexsort(tuple(np.asarray(table[k]) for k in reversed(keys)))
        else:
            order = table.argsort(keys, kind=kind)
        split = CLOCK()
        out = table[order]
        finish = CLOCK()
        cpu = time.process_time_ns() - before
    assert not seen and Table.argsort is OLD
    assert type(order) is np.ndarray and order.dtype == np.intp and order.ndim == 1
    assert order.flags.writeable and order.flags.c_contiguous
    if role != "C":
        assert order.base is None and order.flags.owndata
    assert type(out) is type(table)
    assert all(not np.shares_memory(out[k], table[k]) for k in out.colnames)
    output = {"order": stamp(order), "rows": snapshot(out)}
    assert output == truth
    assert snapshot(table) == source
    return dict(
        stage=stage,
        role=role,
        turn=turn,
        start=start,
        split=split,
        finish=finish,
        cpu=cpu,
        peak=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        result=output,
        routes=[[*key, n] for key, n in (calls or {}).items()],
    )


def gate(rt, arrays, keys, kind, truth, src):
    # Exercise the original Table binding, including its in-place updates.
    table = Table(arrays, copy=True)
    old = tuple(table.columns.values())
    with warnings.catch_warnings(record=True) as seen, rt.capture_dispatch() as route:
        warnings.simplefilter("always")
        with rt.accelerate_table_sort() as run:
            assert stamp(table.argsort(keys, kind=kind)) == truth["order"]
            assert table.sort(keys, kind=kind) is None
    assert not seen and Table.argsort is OLD and run.accepted == 2 and run.restored
    assert all(a is b for a, b in zip(old, table.columns.values(), strict=True))
    assert snapshot(table) == truth["rows"] and snapshot(Table(arrays, copy=False)) == src
    return {
        "routes": [[*key, n] for key, n in route.items()],
        "accepted": run.accepted,
        "restored": run.restored,
        "rows": snapshot(table),
    }


def run(tier, stage, directory, path, package):
    assert stage in {"reference", "gate", "measure"} and tier in TIERS
    assert os.sched_getaffinity(0) == {2}
    assert all(
        os.environ[k + "_NUM_THREADS"] == "1"
        for k in ("OPENBLAS", "OMP", "MKL", "RAYON", "NUMEXPR")
    )
    assert os.environ["PYTHONHASHSEED"] == "0" and not os.environ.get(
        "RASTROPY_DISABLE_ACCELERATION"
    )
    assert (np.__version__, astropy.__version__, pa.__version__) == ("2.5.5", "7.2.4", "23.0.0")
    assert digest(path) == ztf.PINNED_REFERENCE["sha256"]
    assert "rastropy" not in sys.modules
    native = rt = local = None
    if stage != "reference":
        import rastropy as rt
        from rastropy import _native
        from rastropy.table import Table as local

        assert Path(rt.__file__).resolve().parent == package.resolve() / "rastropy"
        native = digest(Path(_native.__file__))
        assert native == "c04584a4eefd122651873d96b4f348cb51f18095701b0c6d822c1b13697b1cf5"
    arrays, keys, kind = prepare(path, tier)
    stock = Table(arrays, copy=False)
    source = snapshot(stock)
    accelerated = None
    if local:
        accelerated = local(arrays, copy=False)
        assert snapshot(accelerated) == source
        assert all(np.shares_memory(stock[k], accelerated[k]) for k in arrays)
    if stage == "reference":
        truth = oracle(arrays, keys, tier)
    else:
        with (directory / (tier + "-reference.jsonl")).open() as f:
            first = json.loads(f.readline())
        assert source == first["source"]
        truth = first["truth"]
    identity = dict(
        tier=tier,
        stage=stage,
        file=ztf.PINNED_REFERENCE["sha256"],
        native=native,
        python=platform.python_version(),
        os=platform.platform(),
        numpy=np.__version__,
        astropy=astropy.__version__,
        arrow=pa.__version__,
        affinity=sorted(os.sched_getaffinity(0)),
        keys=keys,
        kind=kind,
        source=source,
        truth=truth,
        code=digest(Path(__file__)),
        decoder=digest(Path(ztf.__file__)),
    )
    with (directory / f"{tier}-{stage}.jsonl").open("x") as stream:

        def save(record):
            print(json.dumps(record, allow_nan=False), file=stream, flush=True)

        save(identity)
        if stage == "gate":
            save(gate(rt, arrays, keys, kind, truth, source))
        rounds = {"reference": ("A",), "gate": ("DC",), "measure": ("ABCD", *ORDERS)}
        for turn, order in enumerate(rounds[stage], start=-1):
            for role in order:
                table = accelerated if role == "D" else stock
                save(one(table, keys, kind, role, turn, stage, rt, truth, source))
            print(tier, stage, turn, order, flush=True)
    if stage == "reference":
        assert "rastropy" not in sys.modules
    assert digest(path) == identity["file"]


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    run(*sys.argv[1:3], *map(Path, sys.argv[3:]))
