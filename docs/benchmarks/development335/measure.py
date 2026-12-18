"""Retrieve SDSS photometry in order of a target list of quasar names."""

import gc
import gzip
import hashlib
import itertools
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
from astropy.table import Table, index

import rastropy as rt
from benchmarks.sky_search import SDSS_ROWS, SDSS_SHA
from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.development334.measure import SIZES, catalog, clock, elapsed, observe
from rastropy import _native

ARMS = ("stock", "repeat", "rust")
HOSTS = 4
ROUNDS = 12
SEED = 335202612
FILES = (
    ".github/workflows/sdss-name-lookup.yml",
    "docs/benchmarks/development335/measure.py",
    "docs/benchmarks/development335/METHOD.md",
    "docs/benchmarks/development334/measure.py",
    "docs/benchmarks/development275/schedule.py",
    "benchmarks/sky_search.py",
    "src/rastropy/__init__.py",
    "src/rastropy/table/__init__.py",
    "src/rastropy/table/_lookup.py",
    "src/rastropy/_config.py",
    "rust/src/lib.rs",
    "rust/src/index_lookup.rs",
    "Cargo.toml",
    "Cargo.lock",
    "pyproject.toml",
    "uv.lock",
)


def schedule(slot, size):
    rng = random.Random(SEED + 10 * slot + tuple(SIZES).index(size))
    timed = []
    for _ in range(ROUNDS // 6):
        block = list(itertools.permutations(ARMS))
        rng.shuffle(block)
        timed.extend(block)
    return (ARMS, *timed)


def prepare(archive, size, source):
    table = catalog(archive, size)
    with gzip.open(archive, "rt", encoding="ascii") as f:
        names = ["J" + line[:18] for line in itertools.islice(f, 80, None)]
    require(len(names) == len(set(names)) == SDSS_ROWS, "catalog identities")
    names = np.asarray(names)
    bands = 5 if size == "super" else 1
    table["name"] = names[table["row_id"]]
    table.write(source)
    order = np.argsort(np.asarray(table["redshift"])[::bands], kind="stable")
    # Oracle is derived from the original file layout, independent of any index.
    expected = (order[:, None] * bands + np.arange(bands)).ravel()
    require(len(expected) == SIZES[size], "cardinality")
    return names[order], expected


def digest(array):
    return hashlib.sha256(array.tobytes()).hexdigest()


def index_state(t):
    engine = t.indices["name"].index.data
    return [observe(t), list(t.primary_key), digest(engine.cols[0]), digest(engine.row_index)]


def visit(arm, source, target, names, expected, audit):
    before = index.TableLoc._get_row_idxs_as_list
    gc.collect()
    with (
        warnings.catch_warnings(record=True) as messages,
        rt.capture_dispatch() if audit else nullcontext({}) as calls,
    ):
        warnings.simplefilter("always")
        start = clock()
        table = Table.read(source)
        table.add_index("name")
        call = clock()
        with rt.accelerate_index_lookup() if arm == "rust" else nullcontext():
            positions = table.loc_indices[names]
        timers = {"positions": elapsed(call)}
        selected = table[positions]
        timers["selection"] = elapsed(call)
        selected.write(target)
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
    require(not messages and before is index.TableLoc._get_row_idxs_as_list, "warnings or scope")
    routes = {"table.index_lookup|rust|ascii": 1} if arm == "rust" and audit else {}
    require(counts == routes, "routes " + str(counts))
    return dict(
        arm=arm,
        ns=timers,
        observed=observed,
        routes=counts,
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
        require(sha(source) == info["source_fits"], "input changed")
    target.write_text(json.dumps(dict(info=info, rounds=rounds), indent=2) + "\n")


if __name__ == "__main__":
    number = int(sys.argv[1])
    require(number in range(HOSTS), "host")
    tier = tuple(SIZES)[(number + int(sys.argv[2])) % len(SIZES)]
    run(number, tier, Path(sys.argv[3]), Path(sys.argv[4]) / f"{tier}.json")
