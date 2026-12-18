"""Read, index, select and export SDSS photometry with matched FITS I/O settings."""

import gc
import hashlib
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
from astropy.table import Table

import rastropy as rt
from benchmarks.sky_search import SDSS_ROWS, SDSS_SHA
from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.development334.measure import SIZES as ORIGINAL
from docs.benchmarks.development334.measure import clock, elapsed
from docs.benchmarks.development335.measure import digest, index_state, prepare
from docs.benchmarks.development346.measure import COPIES, STRESS
from docs.benchmarks.development348 import measure as prior
from rastropy import _fits_pack, _native

SIZES = {**ORIGINAL, "stress": STRESS}
ARMS = prior.ARMS
HOSTS = 4
ROUNDS = 8
SEED = 349202612
FILES = (
    *prior.FILES,
    ".github/workflows/sdss-table-io.yml",
    "docs/benchmarks/development346/measure.py",
    "docs/benchmarks/development346/oracle.json",
    "docs/benchmarks/development349/measure.py",
    "docs/benchmarks/development349/METHOD.md",
    "rust/src/fits_valid.rs",
    "src/rastropy/_fits_valid.py",
)
ORACLE = json.loads((ROOT / "docs/benchmarks/development346/oracle.json").read_bytes())


def schedule(slot, size):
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
    return (*prior.bindings(), connect.read_table_fits)


def hash_file(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def visit(arm, source, target, names, expected, audit):
    before = bindings()
    search = arm in ("previous", "rust")
    stress = names is None
    gc.collect()
    with (
        warnings.catch_warnings(record=True) as messages,
        rt.capture_dispatch() if audit else nullcontext({}) as calls,
    ):
        warnings.simplefilter("always")
        start = clock()
        with rt.accelerate_fits_tables() if arm == "rust" else nullcontext():
            table = Table.read(source)
        timers = {"read": elapsed(start)}
        if stress:
            selected = table
        else:
            build = clock()
            table.add_index("name")
            timers["index"] = elapsed(build)
            call = clock()
            with (
                rt.accelerate_index_lookup() if search else nullcontext(),
                rt.accelerate_indexed_slicing() if search else nullcontext() as owner,
            ):
                selected = table.loc[names]
            timers["selection"] = elapsed(call)
        output = clock()
        with (
            rt.accelerate_fits_tables()
            if arm == "rust"
            else _fits_pack._writer_scope(release=False)
            if arm == "previous"
            else nullcontext()
        ):
            selected.write(target)
        timers["write"] = elapsed(output)
        timers["fits job"] = elapsed(start)
        if stress:
            observed = dict(
                columns=[digest(c) for c in table.itercols()],
                fits=hash_file(target),
                length=target.stat().st_size,
            )
            require(observed == ORACLE["stress"], "repeat records")
        else:
            bands = 5 if len(expected) > SDSS_ROWS else 1
            ids = np.asarray(selected["row_id"], dtype=np.intp)
            band = np.asarray(selected["band"], dtype=np.intp)
            require(np.all((0 <= band) & (band < 5)) if bands == 5 else np.all(band == 1), "bands")
            positions = ids * 5 + band if bands == 5 else ids
            require(np.array_equal(positions, expected), "request order")
            require(
                all(not np.shares_memory(selected[c], table[c]) for c in table.colnames), "copy"
            )
            observed = dict(
                input=index_state(table),
                output=index_state(selected),
                positions=digest(positions),
                query=digest(names),
                fits=hash_file(target),
            )
        target.unlink()
    counts = {"|".join(k): v for k, v in calls.items()}
    require(not messages and before == bindings(), "warnings or scope")
    routes = {}
    if audit and search:
        routes["fits.table_write|rust|fixed"] = 1
        if arm == "rust":
            routes["fits.table_read|rust|complete"] = 1
            routes["fits.table_release|python|parent"] = 1
        if not stress:
            routes.update(
                {
                    "table.index_lookup|rust|ascii": 1,
                    "table.index_lookup.runs|rust|ascii": 1,
                    "table.index_lookup.rows|rust|array": 1,
                    "table.gather.records|rust|packed": 1,
                }
            )
    require(counts == routes, "routes " + str(counts))
    relabel = {}
    if search and not stress:
        require(
            owner.installed and owner.restored and not owner.fallbacks and not owner.issues, "owner"
        )
        relabel = dict(owner.counts)
        require(
            relabel["accepted"] == relabel["direct_gathers"] == relabel["record_gathers"] == 1,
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
    require(_native.build_info()["profile"] == "release", "release build")
    info.update(
        job=os.environ.get("GITHUB_RUN_ID"),
        astropy=astropy.__version__,
        numpy=np.__version__,
        native=sha(Path(_native.__file__)),
        inputs=SDSS_SHA,
        size=size,
        rows=SIZES[size],
        requests=0 if size == "stress" else min(SIZES[size], SDSS_ROWS),
        sources={name: sha(ROOT / name) for name in FILES},
    )
    rounds = []
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        source = path / "photometry.fits"
        if size == "stress":
            raw = path / "raw.fits"
            _, positions = prepare(archive, "super", raw)
            Table.read(raw)[np.tile(positions, COPIES)].write(source)
            names = expected = None
            require(hash_file(source) == ORACLE["stress"]["fits"], "stress source")
        else:
            names, expected = prepare(archive, size, source)
        info["source_fits"] = hash_file(source)
        for i, order in enumerate(schedule(slot, size)):
            group = []
            for arm in order:
                row = visit(arm, source, path / "selected.fits", names, expected, i == 0)
                if rounds or group:
                    require(
                        row["observed"] == (rounds[0] if rounds else group)[0]["observed"],
                        "reference",
                    )
                if size != "stress":
                    require(row["observed"]["fits"] == ORACLE[size], "independent output")
                group.append(row)
                print(size, i, arm, row["ns"], flush=True)
            rounds.append(group)
        require(hash_file(source) == info["source_fits"], "source changed")
    target.write_text(json.dumps(dict(info=info, rounds=rounds), indent=2) + "\n")


if __name__ == "__main__":
    number = int(sys.argv[1])
    require(number in range(HOSTS), "host")
    tier = tuple(SIZES)[(number + int(sys.argv[2])) % len(SIZES)]
    run(number, tier, Path(sys.argv[3]), Path(sys.argv[4]) / f"{tier}.json")
