"""Balanced, byte-checked Legacy Survey table assembly and FITS selection."""

import gc
import os
import resource
import subprocess
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
from astropy import units as u
from astropy.io import fits
from astropy.io.fits import connect
from astropy.table import Column, Table, column, operations, table

from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.development309.run import canonical, digest, read
from docs.benchmarks.development362.reference import IDENTIFIERS, PHOTOMETRY, REDSHIFTS
from docs.benchmarks.development362.stage import FILES, checksum
from docs.benchmarks.development362.study import (
    BLOCKS,
    FIELDS,
    HERE,
    PATHS,
    ROW_BYTES,
    SOURCES,
    orders,
    route,
    truth,
)
from examples.legacy_photoz import catalog, combine

WALL = time.perf_counter_ns
CPU = time.process_time_ns


def schema(ref, kind):
    spec = ref["tables"]
    names = (
        [list(PHOTOMETRY), [*IDENTIFIERS, *REDSHIFTS]]
        if kind == "projected"
        else [sorted(t, key=lambda k: t[k]["offset"]) for t in spec]
    )
    return names, [
        (key + "_" + label if key in IDENTIFIERS else key, t[key])
        for label, group, t in zip(("photo", "z"), names, spec, strict=True)
        for key in group
    ]


def table_check(t, n, names):
    require(type(t) is Table and len(t) == n and t.colnames == names, "table")
    require(not t.masked and t.primary_key is None and t.meta == {"EXTNAME": "SWEEP"}, "meta")
    require(vars(t)["_first_colname"] == names[0], "cache")
    for col in t.columns.values():
        require(type(col) is Column and not col.indices and col.parent_table is t, "column")
        require(col.meta == {} and col.info._attrs == {}, "column metadata")
        require(col.description is None and col.format is None, "column attributes")


def check_stack(kind, ref, tables, out):
    groups, labels = schema(ref, kind)
    n = ref["rows"]
    table_check(out, n, [name for name, _ in labels])
    require([t.colnames for t in tables] == groups, "input order")
    require(len(labels) == FIELDS[kind], "number of columns")
    inputs = [c for t in tables for c in t.columns.values()]
    layout, total = [], 0
    for col, source, (name, spec) in zip(out.columns.values(), inputs, labels, strict=True):
        shape = (n, 5) if spec["code"] == "5E" else (n,)
        require(col.shape == shape and col.dtype.str == spec["dtype"], name)
        require(col.dtype == source.dtype and col.unit is source.unit, "input type and unit")
        unit = spec["unit"]
        if unit is not None:
            require(str(col.unit).replace(" ", "") == unit.replace(" ", ""), "unit")
        else:
            require(col.unit is None, "unexpected unit")
        require(col.flags.writeable and col.flags.c_contiguous and col.flags.aligned, "layout")
        require(type(col.base) is np.ndarray and col.base.flags.owndata, "storage")
        require(not np.shares_memory(col, source), "alias")
        require(digest(np.asarray(col)) == spec["sha256"], f"data {name}")
        total += col.nbytes
        layout.append(
            [name, spec["sha256"], col.flags.num, list(col.strides), list(source.strides), unit]
        )
    require(total == n * ROW_BYTES[kind], "packed size")
    require(len({id(c.base) for c in out.columns.values()}) == len(labels), "owners")
    # Use binary64 comparisons on the stored float32 values. Row indices,
    # not only selected counts, must agree with the direct-record scan.
    idx = np.flatnonzero(
        (np.asarray(out["Z_PHOT_MEDIAN"], dtype=float) > 0.0)
        & (np.asarray(out["Z_PHOT_STD"], dtype=float) < 0.1)
        & (np.asarray(out["FLUX_R"], dtype=float) > 0.0)
    )
    require(len(idx) == ref["selected"] and digest(idx.astype(">u4")) == ref["indices"], "mask")
    return dict(
        rows=n,
        fields=len(labels),
        packed=total,
        storage=digest(canonical(layout)),
        names=[k for k, _ in labels],
        values=digest(canonical([s["sha256"] for _, s in labels])),
    )


def check_output(ref, result, path, caught):
    n = ref["selected"]
    names = [*PHOTOMETRY, *REDSHIFTS]
    table_check(result, n, names)
    require(len(caught) == 5, "warning count")
    for item in caught:
        require(
            item.category is u.UnitsWarning and "'nanomaggy'" in str(item.message),
            str(item.message),
        )
    with fits.open(path, mode="denywrite", memmap=True) as hdus:
        hdus.verify("exception")
        h = hdus[1]
        require(len(hdus) == 2 and h._data_offset == 8640, "file schema")
        require(h.header["NAXIS1"] == 70 and h.header["NAXIS2"] == n, "data size")
        require(h.columns.names == names, "output names")
        units = [col.unit for col in h.columns]
        expected = [None] * 3 + ["deg"] * 2 + ["nanomaggy"] * 5 + [None] * 6
        require(units == expected, "unit cards")
        for name in names:
            require(h.data[name].tobytes() == result[name].tobytes(), f"round trip {name}")
    raw = path.read_bytes()
    require(digest(raw[8640 : 8640 + 70 * n]) == ref["payload"], "independent output")
    return dict(
        rows=n,
        names=names,
        units=units,
        file=digest(raw),
        payload=ref["payload"],
        indices=ref["indices"],
        size=len(raw),
        warnings=[[w.category.__name__, str(w.message)] for w in caught],
    )


def collect(inputs, dest, ref, name, scope, audit, trace):
    kind = name.split("-")[0]
    nested = []

    def stack(tables):
        cpu, start = CPU(), WALL()
        result = combine(tables)
        nested.append((WALL() - start, CPU() - cpu, tables, result))
        return result

    gc.collect()
    with warnings.catch_warnings(record=True) as caught, audit() as calls:
        warnings.simplefilter("always")
        cpu, start = CPU(), WALL()
        with scope():
            matches = catalog(*inputs, dest, project=kind == "projected", stack=stack)
        wall, process = WALL() - start, CPU() - cpu
    routes = {"|".join(k): v for k, v in (calls or {}).items()}
    require(routes == (route(name) if trace else {}), f"dispatch {routes}")
    ((elapsed, inner_cpu, tables, out),) = nested
    require(0 < elapsed < wall and 0 < inner_cpu < process, "nested clocks")
    evidence = dict(
        stack=check_stack(kind, ref, tables, out),
        job=check_output(ref, matches, dest, caught),
    )
    dest.unlink()
    sample = dict(
        stack=dict(wall=elapsed, cpu=inner_cpu),
        job=dict(wall=wall, cpu=process),
        output=digest(canonical(evidence)),
        rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        calls=routes,
    )
    if trace:
        sample["evidence"] = evidence
    return sample


def hashes(folder, tier):
    return {name: checksum(folder / "inputs" / tier / name) for name in FILES}


def worker(folder, tier, name):
    require(name in PATHS and __debug__, "worker")
    require([astropy.__version__, np.__version__] == ["7.2.4", "2.5.5"], "versions")
    scoped = name.endswith("-current")
    scope, build, binary = nullcontext, None, None
    if scoped:
        import rastropy as rt
        from rastropy import _native

        binary = Path(_native.__file__).resolve()
        require(binary.is_relative_to(folder / "site"), "wheel")
        build = _native.build_info()
        require(build["profile"] == "release" and not build["fast_math"], "release")
        scope = rt.accelerate_hstack
        with scope():
            pass
    else:
        require("rastropy" not in sys.modules, "reference process imported Rastropy")

    ref = truth(tier)
    inputs = [folder / "inputs" / tier / path for path in FILES]
    saved = operations._hstack, operations.hstack, Table.__init__, Column.__new__
    info = dict(
        pid=os.getpid(),
        host=host(),
        inputs=hashes(folder, tier),
        reference={m.__name__: sha(Path(m.__file__)) for m in (column, operations, table, connect)},
        versions=[astropy.__version__, np.__version__],
        binary=sha(binary) if binary else None,
        build=build,
    )
    require(info["inputs"] == ref["inputs"], "input digest")
    print(canonical(info).decode(), flush=True)
    for i, line in enumerate(sys.stdin):
        if line == "stop\n":
            return
        trace = i == 0
        require(line == ("trace\n" if trace else "start\n"), "worker order")
        audit = rt.capture_dispatch if trace and scoped else nullcontext
        dest = folder / f"{name}-{i}.fits"
        sample = collect(inputs, dest, ref, name, scope, audit, trace)
        require(
            (operations._hstack, operations.hstack, Table.__init__, Column.__new__) == saved,
            "scope restoration",
        )
        require(("rastropy" in sys.modules) is scoped, "process isolation")
        print(canonical(sample).decode(), flush=True)


def run(folder, tier):
    target = folder / "records" / f"{tier}.json"
    target.parent.mkdir(exist_ok=True)
    require(not target.exists(), "existing measurements")
    doc = dict(
        tier=tier,
        host=host(),
        sources={k: sha(ROOT / k) for k in SOURCES},
        workers={},
        gate={},
        samples=[],
    )
    children = {}
    ref = truth(tier)

    def visit(name, trace=False):
        kind = name.split("-")[0]
        proc = children[name]
        proc.stdin.write("trace\n" if trace else "start\n")
        proc.stdin.flush()
        sample = read(proc)
        if trace:
            result = sample.pop("evidence")
            require(doc["gate"].setdefault(kind, result) == result, f"warm-up {name}")
        require(sample["output"] == digest(canonical(doc["gate"][kind])), f"drift {name}")
        return sample

    try:
        for name in PATHS:
            paths = [str(ROOT)]
            if name.endswith("-current"):
                paths.insert(0, str(folder / "site"))
            p = subprocess.Popen(
                [sys.executable, "-Bs", str(HERE / "run.py"), str(folder), tier, name],
                env=dict(os.environ, PYTHONPATH=os.pathsep.join(paths)),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
            children[name] = p
            info = doc["workers"][name] = read(p)
            require(info["host"] == doc["host"] and info["inputs"] == ref["inputs"], "worker")
            for key in ("reference", "versions"):
                require(info[key] == doc["workers"][PATHS[0]][key], key)
        doc["warmup"] = {name: visit(name, True) for name in PATHS}
        require(doc["gate"]["wide"]["job"] == doc["gate"]["projected"]["job"], "same file")
        print(tier, "all warm-ups matched", flush=True)
        for i, order in enumerate(orders(BLOCKS[tier]), 1):
            doc["samples"].append(dict(order=order, arms={name: visit(name) for name in order}))
            print(tier, i, "verified", flush=True)
        for p in children.values():
            p.stdin.write("stop\n")
            p.stdin.flush()
            require(p.wait(timeout=60) == 0, "shutdown")
    finally:
        for p in children.values():
            if p.poll() is None:
                p.kill()
                p.wait()

    (binary,) = (folder / "site/rastropy").glob("_native*.so")
    for name in PATHS:
        if name.endswith("-current"):
            require(sha(binary) == doc["workers"][name]["binary"], "binary drift")
    require(host() == doc["host"], "runtime drift")
    require({k: sha(ROOT / k) for k in SOURCES} == doc["sources"], "source drift")
    require(hashes(folder, tier) == ref["inputs"], "input drift")
    with target.open("xb") as file:
        file.write(canonical(doc) + b"\n")


if __name__ == "__main__":
    folder, tier = Path(sys.argv[1]).resolve(), sys.argv[2]
    if len(sys.argv) == 3:
        run(folder, tier)
    else:
        worker(folder, tier, sys.argv[3])
