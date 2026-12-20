"""Validate the public results after closing all clocks for a visit."""

import json

import numpy as np
from astropy import units as u
from astropy.coordinates import EarthLocation
from astropy.coordinates.sites import SiteRegistry
from astropy.table import Column, Table

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development363.reference import GEOGRAPHIC, TIME
from docs.benchmarks.development363.stage import SITE, checksum
from docs.benchmarks.development363.study import BATCH

DTYPE = np.dtype([(k, "<f8") for k in "xyz"])
UNITS = (u.deg, u.deg, u.m)


def prepare(path):
    """Prepare the same quantities for individual calls and the batched alternative."""
    require(path.name == SITE, "observatory sample")
    items = json.loads(path.read_bytes())
    scalar = [
        tuple(row[k] * u.Unit(row[k + "_unit"]) for k in GEOGRAPHIC) for row in items.values()
    ]
    vector = tuple(
        u.Quantity([row[k] for row in items.values()], unit=unit)
        for k, unit in zip(GEOGRAPHIC, UNITS, strict=True)
    )
    return items, scalar, vector


def check_arguments(args, ref, quantity):
    for a, unit in zip(args, UNITS, strict=True):
        require(a.dtype == float and a.shape == (ref["rows"],), "argument shape")
        if quantity:
            require(type(a) is u.Quantity and a.unit is unit, "quantity")
        else:
            require(type(a) is np.ndarray and a.flags.owndata, "plain vector")
    require(digest(np.column_stack(list(map(np.asarray, args)))) == ref["args"], "arguments")


def location(loc, shape, info=False):
    require(type(loc) is EarthLocation and loc.shape == shape, "EarthLocation")
    require(loc.ellipsoid == "WGS84" and loc.dtype == DTYPE, "model or schema")
    attrs = {"_unit", "_ellipsoid"}
    if info:
        attrs.add("info")
    require(set(vars(loc)) == attrs, "attributes")
    a, b, c = loc.base, loc.base.base, loc.base.base.base
    require(type(a) is EarthLocation and a.shape == (*shape, 1), "structured view")
    require(type(b) is u.Quantity and b.shape == (*shape, 3), "quantity view")
    require(type(c) is np.ndarray and c.base is None and c.flags.owndata, "array owner")
    require(all(x.unit is u.m for x in (loc, a, b)), "metres")
    require((loc.flags.num, a.flags.num) == (1283, 1283), "structured flags")
    require(c.shape == b.shape and b.dtype == c.dtype == float, "owner dimensions")
    require(loc.strides == (24,) * len(shape) and a.strides == (*loc.strides, 24), "row stride")
    require(b.strides == c.strides == (*loc.strides, 8), "dense strides")
    require((b.flags.num, c.flags.num) == ((1281, 1285) if shape else (1283, 1287)), "flags")
    require(all(np.shares_memory(loc, getattr(loc, k)) for k in "xyz"), "coordinate views")
    return np.asarray(loc)


def check_sites(ref, prepared, job, scalar, vectors):
    sites, args, vector = prepared
    originals, registry = job
    require(type(registry) is SiteRegistry and originals == sites, "registry inputs")
    check_arguments(vector, ref, True)
    for row in args:
        for q, unit in zip(row, UNITS, strict=True):
            require(type(q) is u.Quantity and q.shape == () and q.unit is unit, "scalar")
    values = np.array([[q.value for q in row] for row in args])
    require(digest(values) == ref["args"], "individual arguments")
    locs = [registry[k] for k in sites]
    require(len(locs) == len(scalar) == ref["rows"] and len(vectors) == BATCH, "calls")
    owners = [id(loc.base.base.base) for loc in (*locs, *scalar, *vectors)]
    require(len(set(owners)) == len(owners), "independent results")
    for sample, info in ((locs, True), (scalar, False)):
        raw = b"".join(location(loc, (), info).tobytes() for loc in sample)
        require(digest(raw) == ref["xyz"], "scalar Cartesian bytes")
    for v in vectors:
        require(digest(location(v, (ref["rows"],))) == ref["xyz"], "vector Cartesian bytes")
    ids = {id(loc): i for i, loc in enumerate(locs)}
    aliases = [[name, ids[id(registry[name])]] for name in registry]
    names = registry.names
    require((len(aliases), len(names)) == (ref["keys"], ref["names"]), "alias counts")
    require(all(id(registry[k]) in ids for k in names), "mixed case lookup")
    labels = [[code, registry[code].info.name] for code in sites]
    require(digest(canonical(labels)) == ref["labels"], "primary labels")
    meta = [loc.info.meta for loc in locs]
    require(digest(canonical([aliases, names, meta])) == ref["aliases"], "membership and meta")
    return dict(keys=len(aliases), names=len(names), labels=ref["labels"], aliases=ref["aliases"])


def check_track(ref, job):
    args, loc = job
    check_arguments(args, ref, False)
    require(digest(location(loc, (ref["rows"],))) == ref["xyz"], "Cartesian bytes")
    return dict(start=ref["start"], stop=ref["stop"], gaps=ref["gaps"])


def output(dest, table, ref, sites):
    n = ref["rows"]
    require(type(table) is Table and len(table) == n and not table.masked, "table")
    if sites:
        labels = ["code", "name", "x", "y", "z"]
        units = [None, None, u.m, u.m, u.m]
        meta = dict(frame="ECEF", datum="WGS84")
        layout = [("<U20", 80), ("<U66", 264)] + [("<f8", 8)] * 3
    else:
        labels = ["START", "STOP", "X", "Y", "Z"]
        units = [u.s, u.s, u.m, u.m, u.m]
        meta = dict(TIME, FRAME="ECEF", DATUM="WGS84", SAMPLE="START")
        layout = [("<f8", 8)] * 2 + [("<f8", 24)] * 3
    require(table.colnames == labels and table.meta == meta, "metadata")
    for name, unit, (code, stride) in zip(labels, units, layout, strict=True):
        c = table[name]
        require(type(c) is Column and c.unit is unit and c.parent_table is table, "column")
        require(c.dtype.str == code and c.strides == (stride,) and c.flags.writeable, "storage")
        require(not c.indices and not c.meta and c.description is None, "column metadata")
    if sites:
        entries = [[str(a), str(b)] for a, b in zip(table["code"], table["name"], strict=True)]
        require(digest(canonical(entries)) == ref["labels"], "exported names")
        require(digest(np.column_stack([np.asarray(table[k]) for k in "xyz"])) == ref["xyz"], "xyz")
        data = dest.read_bytes()
        payload = digest(data[data.index(b"code name x y z\n") :])
    else:
        # Hash the in-memory table independently of the serialized rows.
        cols = [np.asarray(table[k]) for k in labels]
        require(digest(np.column_stack(cols).astype(">f8")) == ref["payload"], "in-memory rows")
        raw = np.memmap(dest, mode="r", dtype="u1", offset=5760, shape=(40 * n,))
        payload = digest(raw)
        del raw
    size = dest.stat().st_size
    file = checksum(dest)
    require(size == ref["size"] and file == ref["file"], "complete file")
    require(payload == ref["payload"], "independent output records")
    return dict(file=file, size=size, payload=payload, columns=labels, units=list(map(str, units)))
