"""Measure complete Table.copy calls on the Fermi LAT week 448 file."""

import argparse
import gc
import hashlib
import json
import resource
import warnings
from contextlib import nullcontext
from pathlib import Path
from time import perf_counter_ns, process_time_ns

import astropy
import numpy as np
from astropy import units as u
from astropy.io import fits
from astropy.table import Table

from docs.benchmarks.development275.schedule import host, orders, require

SOURCE = "d3454db4acd144c19da2a9c538e20f6b30bcd7f0766b62ad3fd3cf0fd93427b0"
SIZES = {"medium": 100_000, "large": 1_000_000, "super": 3_776_789}
KINDS = ("events", "list", "tuple", "array")
ARMS = ("stock", "repeat", "scope", "local")
ORDER = [list(ARMS), *orders(ARMS, 3)]
KEY = "contributing_events"
OP = "metadata.deepcopy"


def file_sha(file):
    with Path(file).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def digest(a):
    h = hashlib.sha256()
    for start in range(0, len(a), 65_536):
        h.update(np.ascontiguousarray(a[start : start + 65_536]).view(np.uint8))
    return h.hexdigest()


def input_table(path, n, kind):
    if kind == "events":
        t = Table.read(path, hdu="EVENTS", format="fits", memmap=True)[:n]
        require(len(t.colnames) == 23 and len(t.meta["HISTORY"]) == 52, "original EVENTS")
        require(len(t) == n and t["ENERGY"].unit == u.MeV, "event count or units")
        return t

    with fits.open(path, memmap=True) as h:
        data = h["EVENTS"].data
        runs = data["RUN_ID"][:n].astype(np.int64)
        events = data["EVENT_ID"][:n].astype(np.int64)
        energy = data["ENERGY"][:n].astype(np.float64)
        require(len(energy) == n, "input size")
        require(runs.min() >= 0 and events.min() >= 0, "negative identifier")
        packed = runs.astype(np.uint64) << 32
        packed |= events.astype(np.uint64)
        require(np.array_equal(runs, packed >> 32), "run id round trip")
        require(np.array_equal(events, packed & 0xFFFFFFFF), "event id round trip")
    edges = np.geomspace(1.0, 1e7, 129)
    counts, _ = np.histogram(energy, bins=edges)
    require(counts.sum() == n, "energy range")
    t = Table({"e_min": edges[:-1] * u.MeV, "e_max": edges[1:] * u.MeV, "counts": counts})
    t.meta = {"week": 448, "events": n, KEY: packed}
    if kind != "array":
        values = packed.tolist()
        t.meta[KEY] = values if kind == "list" else tuple(values)
    return t


def state(t):
    columns = {}
    for name in t.colnames:
        c = t[name]
        a = c.data
        columns[name] = [
            type(c).__name__,
            a.dtype.str,
            list(a.shape),
            list(a.strides),
            a.flags.num,
            type(c.base).__name__,
            str(c.unit),
            c.description,
            c.format,
            c.meta,
            digest(a),
        ]
    meta = t.meta.copy()
    packed = meta.pop(KEY, None)
    provenance = None
    if packed is not None:
        values = np.asarray(packed, dtype="<u8")
        provenance = [type(packed).__name__, len(packed), digest(values)]
    raw = [t.colnames, columns, list(t.meta), meta, provenance]
    return hashlib.sha256(json.dumps(raw, allow_nan=False).encode()).hexdigest()


def independence(source, result, kind):
    require(type(source) is type(result) and result is not source, "result class")
    require(result.meta is not source.meta and type(result.meta) is dict, "metadata identity")
    for k in result.colnames:
        require(not np.shares_memory(result[k], source[k]), "column alias")
    key = "HISTORY" if kind == "events" else KEY
    src, dst = source.meta[key], result.meta[key]
    require((src is dst) == (kind == "tuple"), "metadata alias")
    if kind == "array":
        require(not np.shares_memory(src, dst), "array alias")
        dst[0] += 1
        require(src[0] != dst[0], "array isolation")
    elif kind != "tuple":
        dst.pop()
        require(len(src) == len(dst) + 1, "list isolation")
    c = "ENERGY" if kind == "events" else "counts"
    result[c][0] = -1
    require(source[c][0] >= 0, "column isolation")


def run(t, kind):
    import rastropy as rt
    from rastropy.table import Table as Local

    local = Local(t, copy=False)
    inputs = (state(t), state(local))
    rows = []
    ref = None
    for i, order in enumerate(ORDER):
        for arm in order:
            source = local if arm == "local" else t
            gc.collect()
            with (
                warnings.catch_warnings(record=True) as log,
                rt.capture_dispatch() if i == 0 else nullcontext() as calls,
            ):
                warnings.simplefilter("always")
                cpu = process_time_ns()
                start = perf_counter_ns()
                if arm == "scope":
                    with rt.accelerate_metadata_copies() as scope:
                        result = source.copy()
                else:
                    result = source.copy()
                elapsed = perf_counter_ns() - start
                used = process_time_ns() - cpu
            require(not log, "warnings")
            expected = int(arm == "scope" or (arm == "local" and kind in ("list", "tuple")))
            if i == 0:
                require(calls[OP, "rust", ""] == expected, "dispatch")
            if arm == "scope":
                require(scope.restored and not scope.fallbacks and scope.hits == 1, "scope")
            actual = state(result)
            if ref is None:
                ref = actual
            require(actual == ref, "copied state")
            independence(source, result, kind)
            del result
            require(state(source) == inputs[int(arm == "local")], "source mutation")
            rows.append(
                dict(
                    backend=arm,
                    round=i,
                    total_ns=elapsed,
                    cpu_ns=used,
                    digest=actual,
                    hits=expected if i == 0 else None,
                )
            )
        print(kind, i, "checked", flush=True)
    return dict(source=inputs, output=ref, records=rows)


def main():
    from rastropy import _native

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("size", choices=SIZES)
    parser.add_argument("kind", choices=KINDS)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    require(file_sha(args.file) == SOURCE, "weekly FITS file")
    require(_native.build_info()["profile"] == "release", "release required")
    info = dict(
        host=host(),
        file=SOURCE,
        size=args.size,
        kind=args.kind,
        worker=file_sha(__file__),
        n=SIZES[args.size],
        binary=file_sha(_native.__file__),
        versions={"numpy": np.__version__, "astropy": astropy.__version__},
    )
    t = input_table(args.file, info["n"], args.kind)
    info["rows"] = len(t)
    info["result"] = run(t, args.kind)
    require(file_sha(args.file) == SOURCE, "source drift")
    info["peak_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    with args.output.open("x") as f:
        print(json.dumps(info, sort_keys=True, allow_nan=False, indent=2), file=f)


if __name__ == "__main__":
    main()
