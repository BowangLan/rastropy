"""Measure the cost of collecting indexed rows during SDSS FITS catalog retrieval."""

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
from docs.benchmarks.development334.measure import SIZES, clock, elapsed
from docs.benchmarks.development335 import measure as lookup
from docs.benchmarks.development335.measure import digest, index_state, prepare
from rastropy import _native

ARMS = ("stock", "repeat", "previous", "rust")
HOSTS = 4
ROUNDS = 8
SEED = 347202612
FILES = (
    *lookup.FILES,
    ".github/workflows/sdss-record-gather.yml",
    "docs/benchmarks/development347/measure.py",
    "docs/benchmarks/development347/METHOD.md",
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
        index.TableLoc._get_row_idxs_as_list,
        Table._new_from_slice,
        connect.table_to_hdu,
        index.SlicedIndex.replace_rows,
    )


def visit(arm, source, target, names, expected, audit):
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
        table.add_index("name")
        timers["index"] = elapsed(build)
        call = clock()
        with rt.accelerate_index_lookup() if search else nullcontext():
            positions = table.loc_indices[names]
        timers["positions"] = elapsed(call)
        gather = clock()
        with (
            rt.accelerate_indexed_slicing(records=arm == "rust")
            if search
            else nullcontext() as owner
        ):
            selected = table[positions]
        timers["gather"] = elapsed(gather)
        timers["selection"] = elapsed(call)
        output = clock()
        with rt.accelerate_fits_tables() if search else nullcontext():
            selected.write(target)
        timers["write"] = elapsed(output)
        timers["fits job"] = elapsed(start)
        require(type(positions) is list and all(type(p) is np.int64 for p in positions), "types")
        require(np.array_equal(positions, expected), "quasar and band order")
        require(all(not np.shares_memory(selected[c], table[c]) for c in table.colnames), "copy")
        observed = dict(
            input=index_state(table),
            output=index_state(selected),
            positions=digest(np.asarray(positions)),
            names=digest(names),
            fits=sha(target),
        )
        target.unlink()
    counts = {"|".join(k): v for k, v in calls.items()}
    require(not messages and before == bindings(), "warnings or scope")
    routes = {"table.index_lookup|rust|ascii": 1} if search and audit else {}
    if audit and search:
        routes["table.gather|rust|positions"] = 1
        routes["table.index_lookup.runs|rust|ascii"] = 1
        routes["fits.table_write|rust|fixed"] = 1
    if audit and arm == "rust":
        routes["table.gather.records|rust|packed"] = 1
    require(counts == routes, "routes " + str(counts))
    relabel = {}
    if search:
        require(
            owner.installed and owner.restored and not owner.fallbacks and not owner.issues, "owner"
        )
        relabel = dict(owner.counts)
        require(
            relabel["accepted"] == 1
            and relabel.get("list_gathers", 0) == 1
            and relabel.get("record_gathers", 0) == int(arm == "rust"),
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
    info = host()
    info.update(
        job=os.environ.get("GITHUB_RUN_ID"),
        astropy=astropy.__version__,
        numpy=np.__version__,
        native=sha(Path(_native.__file__)),
        inputs=SDSS_SHA,
        size=size,
        rows=SIZES[size],
        requests=min(SIZES[size], SDSS_ROWS),
        sources={name: sha(ROOT / name) for name in FILES},
    )
    rounds = []
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        source = path / "photometry.fits"
        names, expected = prepare(archive, size, source)
        info["source_fits"] = sha(source)
        for i, order in enumerate(schedule(slot, size)):
            group = []
            for arm in order:
                row = visit(arm, source, path / "selected.fits", names, expected, i == 0)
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
