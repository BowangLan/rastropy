"""Matched public Table.read calls on the DR12Q and ZTF files from study 232."""

import gc
import hashlib
import itertools
import json
import random
import resource
import sys
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
from astropy.io.fits import connect
from astropy.table import Column, Table

import rastropy as rt
from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from docs.benchmarks.development334.measure import clock, elapsed
from rastropy import _native

HERE = Path(__file__).resolve().parent
MANIFEST = HERE.parent / "development232/inputs.jsonl"
INPUTS = {
    m["case"]: m for m in map(json.loads, MANIFEST.read_text().splitlines()) if "-" not in m["case"]
}
WIDTHS = {
    "medium": [18, 8, 8, 4, 8, 4],
    "large": [18, 8, 8, 4, 4, 4, 4, 8, 4, 4, 4, 4, 4, 2, 8, 8, 8, 8, 20, 20, 20, 20, 20],
    "super": [16, 1, 4, 4, 1],
}
ARMS = ("stock", "repeat", "rust")
SEED = 34912024
SOURCES = (
    "src/rastropy/_fits_valid.py",
    "src/rastropy/_fits_pack.py",
    "src/rastropy/__init__.py",
    "rust/src/fits_valid.rs",
    "rust/src/lib.rs",
    "Cargo.lock",
    "uv.lock",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development334/measure.py",
    "docs/benchmarks/development232/inputs.jsonl",
)


def orders(size):
    rng = random.Random(SEED + tuple(WIDTHS).index(size))
    rounds = [ARMS]
    for _ in range(3):
        block = list(itertools.permutations(ARMS))
        rng.shuffle(block)
        rounds.extend(block)
    return rounds


def fields(path, size):
    spec = INPUTS[size]
    raw = path.read_bytes()
    require(
        len(raw) == spec["bytes"] and hashlib.sha256(raw).hexdigest() == spec["sha256"], "source"
    )
    require(sum(WIDTHS[size]) == spec["row"], "row width")
    data = np.frombuffer(raw, "u1", count=spec["row"] * spec["n"], offset=spec["offset"]).reshape(
        spec["n"], -1
    )
    offset = 0
    results = []
    for width in WIDTHS[size]:
        results.append(hashlib.sha256(data[:, offset : offset + width].tobytes()).hexdigest())
        offset += width
    return results


def visit(path, arm, trace, expected):
    before = connect.read_table_fits
    gc.collect()
    with (
        warnings.catch_warnings(record=True) as msgs,
        rt.capture_dispatch() if trace else nullcontext({}) as calls,
    ):
        warnings.simplefilter("always")
        start = clock()
        with rt.accelerate_fits_tables() if arm == "rust" else nullcontext():
            t = Table.read(path)
        ns = elapsed(start)
    require(
        type(t) is Table and not t.masked and before is connect.read_table_fits, "table or scope"
    )
    columns = []
    for c in t.itercols():
        require(type(c) is Column and c.parent_table is t, "column")
        columns.append(
            [
                c.name,
                c.dtype.str,
                list(c.shape),
                list(c.strides),
                c.flags.num,
                str(c.unit),
                c.description,
                c.format,
                repr(c.meta),
                hashlib.sha256(c.tobytes()).hexdigest(),
            ]
        )
    require([c[-1] for c in columns] == expected, "raw field bytes")
    obs = dict(
        columns=columns,
        meta=repr(t.meta),
        warnings=[
            [w.category.__name__, str(w.message), Path(w.filename).name, w.lineno] for w in msgs
        ],
    )
    routes = {"|".join(k): v for k, v in calls.items()}
    require(
        routes == ({"fits.table_read|rust|complete": 1} if trace and arm == "rust" else {}),
        "dispatch",
    )
    return dict(
        arm=arm,
        ns=ns,
        routes=routes,
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        digest=hashlib.sha256(json.dumps(obs).encode()).hexdigest(),
    ), obs


def run(folder, dest):
    info = host()
    require(_native.build_info()["profile"] == "release", "release")
    info.update(
        native=sha(Path(_native.__file__)),
        astropy=astropy.__version__,
        numpy=np.__version__,
        protocol=sha(Path(__file__)),
        sources={k: sha(ROOT / k) for k in SOURCES},
    )
    cases = {}
    for size in WIDTHS:
        path = folder / (size + ".fits")
        expected = fields(path, size)
        reference = None
        records = []
        for i, order in enumerate(orders(size)):
            visits = []
            for arm in order:
                row, obs = visit(path, arm, i == 0, expected)
                if reference is None:
                    reference = obs
                require(obs == reference, "values or warnings")
                visits.append(row)
            records.append(visits)
            print(size, i, [r["ns"][0] for r in visits], flush=True)
        require(sha(path) == INPUTS[size]["sha256"], "input changed")
        cases[size] = dict(
            input=INPUTS[size], fields=expected, observations=reference, rounds=records
        )
    with dest.open("x") as f:
        json.dump(dict(info=info, cases=cases), f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
