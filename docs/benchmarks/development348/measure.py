"""Measure Table.loc selection by name or row ID during SDSS FITS catalog retrieval."""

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
from astropy.io.fits import connect
from astropy.table import Table, index

import rastropy as rt
from benchmarks.sky_search import SDSS_ROWS, SDSS_SHA
from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.development334.measure import SIZES as TIERS
from docs.benchmarks.development334.measure import clock, elapsed, observe
from docs.benchmarks.development335 import measure as lookup
from docs.benchmarks.development335.measure import digest, prepare
from rastropy import _native

SIZES = {**TIERS, **{z + "_id": n for z, n in TIERS.items()}}
ARMS = ("stock", "repeat", "previous", "rust")
HOSTS = 4
ROUNDS = 8
SEED = 348202612
FILES = (
    *lookup.FILES,
    ".github/workflows/sdss-direct-loc.yml",
    "docs/benchmarks/development348/measure.py",
    "docs/benchmarks/development348/METHOD.md",
    "src/rastropy/_index_scope.py",
    "src/rastropy/_ephemeris.py",
    "src/rastropy/_mission_epochs.py",
    "rust/src/index_dense.rs",
    "rust/src/fits_pack.rs",
    "rust/src/record_gather.rs",
    "src/rastropy/_fits_pack.py",
)


def schedule(slot, size):
    # In each block of four rounds every arm appears in every position
    # and immediately precedes every other arm exactly once.
    rng = random.Random(SEED + 10 * slot + tuple(SIZES).index(size))
    timed = []
    for _ in range(ROUNDS // 4):
        labels = list(ARMS)
        rng.shuffle(labels)
        block = [tuple(labels[(k + i) % 4] for k in (0, 1, 3, 2)) for i in range(4)]
        rng.shuffle(block)
        timed.extend(block)
    return (ARMS, *timed)


def bindings():
    return (
        index.TableLoc.__getitem__,
        index.TableLoc._get_row_idxs_as_list,
        Table._new_from_slice,
        connect.table_to_hdu,
        index.SlicedIndex.replace_rows,
    )


def index_state(table, key):
    engine = table.indices[key].index.data
    return [
        observe(table),
        list(table.primary_key),
        digest(engine.cols[0]),
        digest(engine.row_index),
    ]


def visit(arm, source, target, key, query, expected, audit):
    bands = 5 if len(expected) > SDSS_ROWS else 1
    ascii_key = key == "name"
    before = bindings()
    search = arm in ("previous", "rust")
    gc.collect()
    with (
        warnings.catch_warnings(record=True) as messages,
        rt.capture_dispatch() if audit else nullcontext({}) as calls,
    ):
        warnings.simplefilter("always")
        start = clock()
        table = Table.read(source)
        timers = {"read": elapsed(start)}
        build = clock()
        table.add_index(key)
        timers["index"] = elapsed(build)
        call = clock()
        with (
            rt.accelerate_index_lookup(direct=arm == "rust") if search else nullcontext(),
            rt.accelerate_indexed_slicing() if search else nullcontext() as owner,
        ):
            selected = table.loc[query]
        timers["selection"] = elapsed(call)
        output = clock()
        with rt.accelerate_fits_tables() if search else nullcontext():
            selected.write(target)
        timers["write"] = elapsed(output)
        timers["fits job"] = elapsed(start)
        ids = np.asarray(selected["row_id"], dtype=np.intp)
        band = np.asarray(selected["band"], dtype=np.intp)
        require(np.all((0 <= band) & (band < 5)) if bands == 5 else np.all(band == 1), "bands")
        positions = ids * 5 + band if bands == 5 else ids
        require(np.array_equal(positions, expected), "quasar and band order")
        require(all(not np.shares_memory(selected[c], table[c]) for c in table.colnames), "copy")
        observed = dict(
            input=index_state(table, key),
            output=index_state(selected, key),
            positions=digest(np.asarray(positions)),
            query=digest(query),
            fits=sha(target),
        )
        target.unlink()
    counts = {"|".join(k): v for k, v in calls.items()}
    require(not messages and before == bindings(), "warnings or scope")
    routes = {}
    if audit and search:
        if ascii_key:
            routes["table.index_lookup.runs|rust|ascii"] = 1
        routes["table.index_lookup|rust|" + ("ascii" if ascii_key else "1")] = 1
        routes["fits.table_write|rust|fixed"] = 1
        routes["table.gather.records|rust|packed"] = 1
        if arm == "rust":
            routes["table.index_lookup.rows|rust|array"] = 1
        else:
            routes["table.gather|rust|positions"] = 1
    require(counts == routes, "routes " + str(counts))
    relabel = {}
    if search:
        require(
            owner.installed and owner.restored and not owner.fallbacks and not owner.issues, "owner"
        )
        relabel = dict(owner.counts)
        require(
            relabel["accepted"] == 1
            and relabel.get("list_gathers", 0) == int(arm == "previous")
            and relabel.get("direct_gathers", 0) == int(arm == "rust")
            and relabel["record_gathers"] == 1,
            "relabel",
        )
    return dict(
        arm=arm,
        ns=timers,
        observed=observed,
        routes=counts,
        relabel=relabel,
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


def run(slot, size, archive, target):
    tier = size.removesuffix("_id")
    key = "name" if size == tier else "row_id"
    info = host()
    info.update(
        job=os.environ.get("GITHUB_RUN_ID"),
        astropy=astropy.__version__,
        numpy=np.__version__,
        native=sha(Path(_native.__file__)),
        inputs=SDSS_SHA,
        size=tier,
        key=key,
        rows=SIZES[size],
        requests=min(SIZES[size], SDSS_ROWS),
        sources={name: sha(ROOT / name) for name in FILES},
    )
    rounds = []
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        source = path / "photometry.fits"
        names, expected = prepare(archive, tier, source)
        bands = 5 if tier == "super" else 1
        query = names if key == "name" else expected[::bands] // bands
        info["source_fits"] = sha(source)
        for i, order in enumerate(schedule(slot, size)):
            group = []
            for arm in order:
                row = visit(arm, source, path / "selected.fits", key, query, expected, i == 0)
                if rounds or group:
                    require(
                        row["observed"] == (rounds[0] if rounds else group)[0]["observed"],
                        "reference",
                    )
                group.append(row)
                print(size, i, arm, row["ns"], flush=True)
            rounds.append(group)
        result = dict(info=info, rounds=rounds)
        require(sha(source) == info["source_fits"], "input changed")
    target.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    number = int(sys.argv[1])
    require(number in range(HOSTS), "host")
    tier = tuple(SIZES)[(number + int(sys.argv[2])) % len(SIZES)]
    run(number, tier, Path(sys.argv[3]), Path(sys.argv[4]) / f"{tier}.json")
