"""Construct a redshift-ordered SDSS quasar catalog from scalar records."""

import gc
import hashlib
import itertools
import json
import operator
import os
import resource
import sys
import tempfile
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
from astropy.table import Column, Table

import rastropy as rt
from benchmarks.sky_search import SDSS_ROWS, SDSS_SHA
from docs.benchmarks.development275.schedule import ROOT, host, require, sha
from rastropy import _native

HERE = Path(__file__).resolve().parent
SIZES = {"medium": 10000, "large": SDSS_ROWS, "super": SDSS_ROWS * 5}
ARMS = ("stock", "repeat", "rust")
ORDER = (ARMS, *itertools.permutations(ARMS))
KINDS = ("indexed rows", "sequences", "dictionaries")
FILES = (
    ".github/workflows/sdss-rows.yml",
    "docs/benchmarks/development334/measure.py",
    "docs/benchmarks/development334/METHOD.md",
    "docs/benchmarks/development275/schedule.py",
    "benchmarks/sky_search.py",
    "src/rastropy/__init__.py",
    "src/rastropy/table/__init__.py",
    "src/rastropy/table/_rows.py",
    "src/rastropy/_config.py",
    "rust/src/lib.rs",
    "rust/src/table_rows.rs",
    "Cargo.toml",
    "Cargo.lock",
    "pyproject.toml",
    "uv.lock",
)


def catalog(archive, size):
    require(sha(archive) == SDSS_SHA, "DR7 archive")
    data = np.loadtxt(archive, skiprows=80, usecols=range(1, 14))
    require(data.shape == (SDSS_ROWS, 13) and np.isfinite(data).all(), "DR7 data")
    count = min(SIZES[size], SDSS_ROWS)
    # File columns 5..14 are u, g, r, i, z PSF magnitudes and their errors.
    bands = [0, 1, 2, 3, 4] if size == "super" else [1]
    ids = np.repeat(np.arange(count), len(bands))
    band = np.tile(bands, count)
    return Table(
        dict(
            row_id=ids,
            band=band,
            ra=data[ids, 0],
            dec=data[ids, 1],
            redshift=data[ids, 2],
            mag=data[ids, 3 + 2 * band],
            mag_error=data[ids, 4 + 2 * band],
        )
    )


def observe(t):
    require(type(t) is Table and not t.masked and not t.meta, "table type")
    fields = []
    for name, c in t.columns.items():
        require(type(c) is Column and c.parent_table is t, "column class")
        fields.append(
            [
                name,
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
    return hashlib.sha256(json.dumps(fields).encode()).hexdigest()


def clock():
    return time.perf_counter_ns(), time.process_time_ns()


def elapsed(start):
    return [end - begin for begin, end in zip(start, clock(), strict=True)]


def construct(arm, rows, options):
    start = clock()
    with rt.accelerate_table_rows() if arm == "rust" else nullcontext():
        result = Table(rows=rows, **options)
    return result, elapsed(start)


def visit(arm, source, target, prepared, audit):
    before = Table.__init__
    gc.collect()
    timers = {}
    observed = {}
    with (
        warnings.catch_warnings(record=True) as messages,
        rt.capture_dispatch() if audit else nullcontext({}) as calls,
    ):
        warnings.simplefilter("always")
        start = clock()
        input_table = Table.read(source)
        rows = sorted(input_table, key=operator.itemgetter("redshift"))
        out, timers[KINDS[0]] = construct(arm, rows, {})
        out.write(target)
        timers["fits job"] = elapsed(start)
        observed["input"] = observe(input_table)
        observed[KINDS[0]] = observe(out)
        observed["fits"] = sha(target)
        target.unlink()
        require(np.all(np.diff(out["redshift"]) >= 0), "redshift order")
        require(
            all(not np.shares_memory(out[k], input_table[k]) for k in out.colnames), "ownership"
        )
        del out, rows, input_table
        for k, (values, options) in zip(KINDS[1:], prepared, strict=True):
            gc.collect()
            value, timers[k] = construct(arm, values, options)
            observed[k] = observe(value)
            del value
    counts = {"|".join(k): v for k, v in calls.items()}
    require(not messages and before is Table.__init__, "warnings or restoration")
    require(
        counts == ({f"table.rows|rust|{k}": 1 for k in KINDS} if arm == "rust" and audit else {}),
        "routes " + str(counts),
    )
    require(len({observed[k] for k in KINDS}) == 1, "different representations")
    return dict(
        arm=arm,
        ns=timers,
        observed=observed,
        routes=counts,
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


def prepare(source):
    t = Table.read(source)
    names = t.colnames
    order = np.argsort(t["redshift"], kind="stable")
    values = [np.asarray(t[k])[order].tolist() for k in names]
    return [
        (list(zip(*values, strict=True)), {"names": names}),
        ([dict(zip(names, row, strict=True)) for row in zip(*values, strict=True)], {}),
    ]


def run(size, archive, target):
    info = host()
    info.update(
        job=os.environ.get("GITHUB_RUN_ID"),
        astropy=astropy.__version__,
        numpy=np.__version__,
        native=sha(Path(_native.__file__)),
        inputs=SDSS_SHA,
        size=size,
        rows=SIZES[size],
        sources={name: sha(ROOT / name) for name in FILES},
    )
    rounds = []
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        source = path / "measurements.fits"
        table = catalog(archive, size)
        require(len(table) == SIZES[size], "size")
        table.write(source)
        del table
        info["source_fits"] = sha(source)
        prepared = prepare(source)
        for i, order in enumerate(ORDER):
            group = []
            for arm in order:
                row = visit(arm, source, path / "sorted.fits", prepared, i == 0)
                if rounds or group:
                    require(
                        row["observed"] == (rounds[0] if rounds else group)[0]["observed"],
                        "reference",
                    )
                group.append(row)
                print(i, arm, row["ns"], flush=True)
            rounds.append(group)
        require(sha(source) == info["source_fits"], "input changed")
    target.write_text(json.dumps(dict(info=info, rounds=rounds), indent=2) + "\n")


if __name__ == "__main__":
    run(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]))
