"""Real ZTF DR24 visit aggregation on original tables, local tables or packed lists."""

import hashlib
from contextlib import nullcontext
from time import perf_counter_ns as tick

import numpy as np
import pyarrow.parquet as pq
from astropy.stats import biweight_location, biweight_scale
from astropy.table import Table

TIERS = {"medium": 22781, "large": 128610, "super": 899259}
FIELDS = [
    "objectid",
    "nepochs",
    *["lightcurve." + f for f in ("hmjd", "mag", "magerr", "catflags")],
]
CUT = 0.10
META = {"release": "DR24", "good_visits": 20}
ANNOTATIONS = dict(unit="mag", description="ZTF visit magnitude", format=".6f")


def prepare(path, limit, streaming=False):
    # Decode only the row groups needed for this prefix, in file order.
    arrays = [[], [], []]
    remaining = limit
    raw = good = 0
    with pq.ParquetFile(path) as reader:
        if streaming:
            blocks = reader.iter_batches(batch_size=16384, columns=FIELDS, use_threads=False)
        else:
            blocks = (
                reader.read_row_group(i, columns=FIELDS, use_threads=False)
                for i in range(reader.num_row_groups)
            )
        for block in blocks:
            batch = block.slice(0, remaining)
            ids = batch["objectid"].to_numpy()
            lengths = batch["nepochs"].to_numpy()
            curves = batch["lightcurve"] if streaming else batch["lightcurve"].combine_chunks()
            times, mag, error, flags = [
                curves.field(name).flatten().to_numpy()
                for name in ("hmjd", "mag", "magerr", "catflags")
            ]
            valid = (
                np.isfinite(times)
                & np.isfinite(mag)
                & np.isfinite(error)
                & (error > 0)
                & (flags == 0)
            )
            ends = lengths.cumsum()
            assert ends[-1] == len(mag) and lengths.min() > 0
            sizes = np.add.reduceat(valid, np.r_[0, ends[:-1]])
            keep = sizes >= 20
            raw += int(ends[-1])
            good += int(sizes.sum())
            arrays[0].append(ids[keep])
            arrays[1].append(sizes[keep])
            arrays[2].append(mag[valid & np.repeat(keep, lengths)])
            remaining -= len(ids)
            if not remaining:
                break
    ids, sizes, mag = map(np.concatenate, arrays)
    assert remaining == 0 and sizes.sum() == len(mag) and mag.dtype == np.float32
    return ids, sizes, mag, raw, good


def stamp(a):
    x = np.asarray(a)
    return dict(
        dtype=x.dtype.str, shape=list(x.shape), sha256=hashlib.sha256(x.tobytes()).hexdigest()
    )


def state(t):
    assert isinstance(t, Table) and all(c.parent_table is t for c in t.columns.values())
    return dict(
        fields=sorted(vars(t)),
        first=vars(t).get("_first_colname"),
        meta=t.meta,
        order=t.colnames,
        columns={
            name: dict(
                values=stamp(x),
                flags=x.flags.num,
                strides=list(x.strides),
                base=type(x.base).__name__,
                cls=type(x).__name__,
                fields=sorted(vars(x)),
                unit=str(x.unit),
                description=x.description,
                format=x.format,
                meta=x.meta,
            )
            for name, x in t.columns.items()
        },
    )


def validate_samples(ids, sizes, mag, order, center, scale):
    # Independently index an evenly-spaced sample in output order.
    # Log the actual scalar reference results through direct calls.
    idx = np.unique(np.linspace(0, len(ids) - 1, 257, dtype=int))
    offsets = np.r_[0, sizes.cumsum()]
    for fn, t in ((biweight_location, center), (biweight_scale, scale)):
        samples = np.array([fn(mag[offsets[j] : offsets[j + 1]]) for j in order[idx]])
        assert samples.tobytes() == t["mag"][idx].tobytes()
    return len(idx)


def run(path, tier, role, r, gate):
    limit = TIERS[tier]
    cls = r.table.Table if role == "E" else Table
    scope = r.accelerate_tables(aggregate=True) if role == "C" else nullcontext()
    if role == "D":
        from rastropy.table.lightcurve import read_lightcurves
    start = tick()
    with scope:
        if role == "D":
            packed = read_lightcurves(path, limit=limit, minimum=20)
            ids, sizes, mag, raw, good = packed
            loaded = grouped = tick()
            center = packed.aggregate(biweight_location, meta=META, **ANNOTATIONS)
            middle = tick()
            scale = packed.aggregate(biweight_scale, meta=META, **ANNOTATIONS)
        else:
            ids, sizes, mag, raw, good = prepare(path, limit)
            loaded = tick()
            t = cls({"objectid": np.repeat(ids, sizes), "mag": mag}, meta=META)
            for name, val in ANNOTATIONS.items():
                setattr(t["mag"], name, val)
            g = t.group_by("objectid")
            grouped = tick()
            center = g.groups.aggregate(biweight_location)
            middle = tick()
            scale = g.groups.aggregate(biweight_scale)
        reduced = tick()
        selected = scale[scale["mag"] >= CUT]
    end = tick()
    times = dict(
        total=end - start,
        read=loaded - start,
        group=grouped - loaded,
        location=middle - grouped,
        scale=reduced - middle,
        callbacks=reduced - grouped,
        select=end - reduced,
    )
    tables = (center, scale, selected)
    order = np.argsort(ids, kind="stable")
    assert np.all(np.diff(ids[order]) > 0) and sizes.min() >= 20
    assert len(mag) == sizes.sum() and len(mag) <= good <= raw
    for table in tables:
        assert type(table) is cls and table.colnames == ["objectid", "mag"]
        assert np.isfinite(table["mag"]).all() and table["mag"].dtype == np.float64
        assert table.meta == META and table.meta is not META
        assert all(
            not np.shares_memory(table[k], src)
            for k, src in zip(table.colnames, [ids, mag], strict=True)
        )
    assert np.all(scale["mag"] >= 0)
    assert np.array_equal(center["objectid"], ids[order]) and np.array_equal(
        scale["objectid"], ids[order]
    )
    for col in scale.colnames:
        assert np.array_equal(selected[col], scale[col][scale["mag"] >= CUT])
        assert not np.shares_memory(selected[col], scale[col])
        assert not np.shares_memory(center[col], scale[col])
    data = dict(
        records=limit,
        raw=raw,
        good=good,
        sources=len(ids),
        visits=len(mag),
        longest=int(sizes.max()),
        retained=len(selected),
        input=[stamp(x) for x in (ids, sizes, mag)],
        out=[state(t) for t in tables],
    )
    if role != "D":
        assert np.array_equal(g.groups.indices, np.r_[0, sizes[order].cumsum()])
        assert np.array_equal(g["objectid"][g.groups.indices[:-1]], ids[order])
        assert np.array_equal(t["mag"], mag) and np.array_equal(
            t["objectid"], np.repeat(ids, sizes)
        )
        data["grouped"] = [stamp(x) for x in (g.groups.indices, g["objectid"], g["mag"])]
    if gate:
        data["checked"] = validate_samples(ids, sizes, mag, order, center, scale)
    return times, data
