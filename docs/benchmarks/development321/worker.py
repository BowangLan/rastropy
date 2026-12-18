"""One ZTF DR24 catalog selection in a fresh interpreter."""

import gc
import hashlib
import json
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
from astropy.table import Column, Table
from astropy.table.groups import TableGroups

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "development275"))
from schedule import require, sha  # noqa: E402

TIERS = {"medium": 22781, "large": 128610, "super": 899259}
ARMS = ("stock", "control", "current", "packed")
FIELDS = [
    "objectid",
    "nepochs",
    *["lightcurve." + k for k in ("hmjd", "mag", "magerr", "catflags")],
]
ATTRS = dict(unit="mag", description="ZTF magnitude scatter", format=".7g")
META = {"release": "ZTF DR24", "min_good": 20}
INPUT = "d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30"


def read(path, limit):
    parts = []
    raw = good = 0
    with pq.ParquetFile(path) as reader:
        for batch in reader.iter_batches(batch_size=65536, columns=FIELDS, use_threads=False):
            b = batch.slice(0, limit)
            ids = b["objectid"].to_numpy()
            lengths = b["nepochs"].to_numpy().astype("i8", copy=False)
            lc = b["lightcurve"]
            t, x, err, flags = [
                lc.field(k).flatten().to_numpy() for k in ("hmjd", "mag", "magerr", "catflags")
            ]
            ok = np.isfinite(t) & np.isfinite(x) & np.isfinite(err) & (err > 0) & (flags == 0)
            require(lengths.min() > 0 and lengths.sum() == x.size and x.dtype == np.float32, "rows")
            counts = np.add.reduceat(ok, np.r_[0, lengths.cumsum()[:-1]])
            keep = counts >= META["min_good"]
            raw += len(x)
            good += int(counts.sum())
            visits = np.repeat(keep, lengths)
            parts.append(
                (ids[keep], lengths[keep], np.where(ok[visits], x[visits], np.float32(np.nan)))
            )
            limit -= len(b)
            if not limit:
                break
    require(not limit, "short input")
    ids, sizes, values = map(np.concatenate, zip(*parts, strict=True))
    return ids, sizes, values, raw, good


def stamp(values):
    a = np.asarray(values)
    return [
        a.dtype.str,
        list(a.shape),
        hashlib.sha256(memoryview(np.ascontiguousarray(a))).hexdigest(),
    ]


def state(table):
    require(type(table) is Table and table.colnames == ["objectid", "mag"], "container")
    require(table.meta == META and table.meta is not META, "metadata")
    for x in table.columns.values():
        require(type(x) is Column and x.parent_table is table, "column ownership")
    return dict(
        fields=sorted(vars(table)),
        first=vars(table).get("_first_colname"),
        meta=table.meta,
        columns=[
            dict(
                data=stamp(c),
                flags=c.flags.num,
                strides=list(c.strides),
                base=type(c.base).__name__,
                fields=sorted(vars(c)),
                unit=str(c.unit),
                description=c.description,
                format=c.format,
                name=c.name,
                meta=c.meta,
            )
            for c in table.columns.values()
        ],
    )


def clock():
    return time.perf_counter_ns(), time.process_time_ns()


def visit(path, tier, arm, output, trace):
    rt = packed = binary = None
    if arm in ("current", "packed"):
        import rastropy as rt
        from rastropy import _native
        from rastropy.table.lightcurve import LightCurves

        binary = sha(Path(_native.__file__))
        packed = LightCurves
    else:
        require("rastropy" not in sys.modules, "stock import")
    bindings = Table.group_by, TableGroups.aggregate
    log = rt.capture_dispatch() if trace and rt else nullcontext()
    gc.collect()
    with warnings.catch_warnings(record=True) as caught, log as calls:
        warnings.simplefilter("always")
        start = clock()
        with rt.accelerate_tables(aggregate=True) if arm == "current" else nullcontext():
            entered = clock()
            ids, sizes, values, raw, good = read(path, TIERS[tier])
            loaded = clock()
            if arm == "packed":
                curves = packed(ids, sizes, values, raw, good)
                grouped = clock()
                scores = curves.aggregate(np.nanstd, meta=META, **ATTRS)
            else:
                t = Table({"objectid": np.repeat(ids, sizes), "mag": values}, meta=META)
                for name, val in ATTRS.items():
                    setattr(t["mag"], name, val)
                g = t.group_by("objectid")
                grouped = clock()
                scores = g.groups.aggregate(np.nanstd)
            reduced = clock()
            selected = scores[scores["mag"] >= 0.1]
            selected.write(output, format="ascii.ecsv")
        end = clock()
    require(not caught and (Table.group_by, TableGroups.aggregate) == bindings, "warnings or leak")
    if not rt:
        require("rastropy" not in sys.modules, "stock contamination")
    order = np.argsort(ids, kind="stable")
    require(np.all(np.diff(ids[order]) > 0), "unique targets")
    require(np.array_equal(scores["objectid"], ids[order]), "sorted sources")
    require(np.isfinite(scores["mag"]).all() and scores["mag"].dtype == "f4", "score type")
    require((scores["mag"] >= 0).all() and len(selected) > 0, "selection")
    for k, a in zip(scores.colnames, [ids, values], strict=True):
        require(not np.shares_memory(scores[k], a), "score alias")
        require(not np.shares_memory(scores[k], selected[k]), "selection alias")
    states = dict(scores=state(scores), selected=state(selected), file=sha(output))
    if arm != "packed":
        states["grouped"] = dict(
            data=state(g), edges=stamp(g.groups.indices), keys=stamp(g.groups.keys["objectid"])
        )
        require(np.array_equal(np.diff(g.groups.indices), sizes[order]), "partition")
    if trace:
        offsets = np.r_[0, sizes.cumsum()]
        for j in np.unique(np.linspace(0, len(ids) - 1, 129, dtype=int)):
            i = order[j]
            ref = np.nanstd(values[offsets[i] : offsets[i + 1]])
            require(ref.tobytes() == scores["mag"][j].tobytes(), "independent source")
    clocks = dict(
        total=(start, end),
        read=(entered, loaded),
        group=(loaded, grouped),
        callback=(grouped, reduced),
        write=(reduced, end),
    )
    return dict(
        arm=arm,
        binary=binary,
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        ns={k: [b[0] - a[0], b[1] - a[1]] for k, (a, b) in clocks.items()},
        data=dict(
            input=[stamp(a) for a in (ids, sizes, values)],
            raw=raw,
            good=good,
            sources=len(ids),
            visits=len(values),
            missing=int(np.isnan(values).sum()),
            longest=int(sizes.max()),
            retained=len(selected),
        ),
        observed=states,
        calls={"|".join(k): v for k, v in (calls or {}).items()},
        versions=dict(astropy=astropy.__version__, numpy=np.__version__, pyarrow=pa.__version__),
    )


if __name__ == "__main__":
    file, tier, arm, out, phase = sys.argv[1:]
    print(json.dumps(visit(Path(file), tier, arm, Path(out), phase == "warm"), allow_nan=False))
