"""Table.loc byte-order control with matching packed arrays and fresh indexes."""

import gc
import json
import os
import random
import resource
import sys
import tempfile
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
from astropy.table import Table

import rastropy as rt
from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.development348 import measure as main
from rastropy import _native

CASES = ("native", "native_sample", "fits_sample")
SAMPLE = 2048
SEED = 348202613
FILES = (
    *main.FILES,
    ".github/workflows/sdss-loc-order.yml",
    "docs/benchmarks/development348/control.py",
    "docs/benchmarks/development348/ORDER.md",
)


def schedule(slot, tier):
    rng = random.Random(SEED + slot * 10 + tuple(main.TIERS).index(tier))
    groups = []
    for arms in main.schedule(slot, tier):
        # Rotate preparation order so neither endian setting always runs first.
        cases = list(CASES)
        rng.shuffle(cases)
        groups.append([(case, arm) for case in cases for arm in arms])
    return groups


def fixture(source, expected, case):
    fields = [(k, c.dtype) for k, c in source.columns.items()]
    require(fields[0] == ("row_id", np.dtype(">i8")), "FITS integer")
    if case != "fits_sample":
        fields[0] = ("row_id", np.dtype("<i8"))
    packed = np.empty(len(source), dtype=fields)
    for name in source.colnames:
        packed[name] = np.asarray(source[name])
    bands = 5 if len(source) > main.SDSS_ROWS else 1
    query = expected[::bands] // bands
    if case != "native":
        query = query[np.arange(SAMPLE) * len(query) // SAMPLE]
    positions = (query[:, None] * bands + np.arange(bands)).ravel()
    rows = np.argsort(positions, kind="stable")
    selected = packed[positions]
    hashes = [main.digest(selected[k]) for k in source.colnames]
    return (
        packed,
        query,
        dict(
            endian=packed["row_id"].dtype.str,
            columns=hashes,
            query=main.digest(query),
            positions=main.digest(positions),
            labels=main.digest(rows),
            keys=main.digest(selected["row_id"][rows]),
            source=main.digest(packed),
            count=len(positions),
        ),
    )


def visit(arm, data, audit):
    source, ids, expected = data
    before = main.bindings()
    table = Table(source, copy=False)
    table.add_index("row_id")
    key = table.indices["row_id"].index.data.cols[0]
    require(key.dtype.str == expected["endian"], "index order")
    fast = arm in ("previous", "rust")
    gc.collect()
    with (
        warnings.catch_warnings(record=True) as events,
        rt.capture_dispatch() if audit else nullcontext({}) as calls,
    ):
        warnings.simplefilter("always")
        start = main.clock()
        with (
            rt.accelerate_index_lookup(direct=arm == "rust") if fast else nullcontext(),
            rt.accelerate_indexed_slicing() if fast else nullcontext() as owner,
        ):
            selected = table.loc[ids]
        ns = main.elapsed(start)
    require(not events and main.bindings() == before, "events and restoration")
    routes = {"|".join(k): v for k, v in calls.items()}
    desired = {}
    if audit and fast:
        desired["table.index_lookup|rust|1"] = 1
        desired[
            "table.index_lookup.rows|rust|array" if arm == "rust" else "table.gather|rust|positions"
        ] = 1
        if len(selected) >= 4096:
            desired["table.gather.records|rust|packed"] = 1
    require(routes == desired, "unexpected dispatch " + str(routes))
    if fast:
        require(owner.installed and owner.restored and not owner.issues, "slicing")
        require(owner.counts["direct_gathers"] == int(arm == "rust"), "direct")
        require(owner.counts["list_gathers"] == int(arm == "previous"), "list")
        require(owner.counts["record_gathers"] == int(len(selected) >= 4096), "records")
    require(selected.colnames == table.colnames and selected.primary_key == ("row_id",), "shape")
    require(len(selected) == expected["count"], "row count")
    require([main.digest(c) for c in selected.itercols()] == expected["columns"], "values")
    for name, c in selected.columns.items():
        require(c.dtype == table[name].dtype and not np.shares_memory(c, table[name]), "storage")
    index = selected.indices["row_id"].index.data
    require(main.digest(index.cols[0]) == expected["keys"], "index keys")
    require(main.digest(index.row_index) == expected["labels"], "index labels")
    require(
        main.digest(source) == expected["source"] and main.digest(ids) == expected["query"], "input"
    )
    return dict(
        arm=arm,
        ns=ns,
        routes=routes,
        counts=dict(owner.counts) if fast else {},
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


def run(slot, tier, archive, target):
    info = host()
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "input.fits"
        _, expected = main.prepare(archive, tier, path)
        info.update(
            source_fits=sha(path),
            astropy=astropy.__version__,
            numpy=np.__version__,
            tier=tier,
            job=os.environ.get("GITHUB_RUN_ID"),
            native=sha(Path(_native.__file__)),
            sources={f: sha(ROOT / f) for f in FILES},
        )
        source = Table.read(path)
    inputs = {key: fixture(source, expected, key) for key in CASES}
    rounds = []
    for i, group in enumerate(schedule(slot, tier)):
        visits = []
        for key, arm in group:
            record = visit(arm, inputs[key], i == 0)
            visits.append(dict(case=key, **record))
            print(tier, i, key, arm, record["ns"], flush=True)
        rounds.append(visits)
    data = dict(info=info, fixtures={k: v[2] for k, v in inputs.items()}, rounds=rounds)
    target.write_text(json.dumps(data) + "\n")


if __name__ == "__main__":
    slot = int(sys.argv[1])
    require(slot in range(main.HOSTS), "host")
    tier = tuple(main.TIERS)[(slot + int(sys.argv[2])) % len(main.TIERS)]
    run(slot, tier, Path(sys.argv[3]), Path(sys.argv[4]) / f"{tier}.json")
