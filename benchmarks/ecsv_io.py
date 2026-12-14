"""Paired file reads and write/read cycles on the actual ZTF DR24 observations.

Use a new journal path per half. No observations are replaced. No measurements
or data preparation require network access.
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import resource
import tempfile
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from astropy.io import ascii
from astropy.io.ascii.ecsv import Ecsv, EcsvData
from astropy.table import Table

import rastropy
from benchmarks.ecsv import ROLES, STUDY, digest, identity, order, state, tables
from rastropy.table import _ecsv_read

READER = ("table.read.ecsv", "rust", "scalar columns")
WRITER = ("table.write.ecsv", "rust", "scalar rows")
SIZES = ("medium", "large", "super")
MODES = ("read", "cycle")


def runtime():
    return dict(
        **identity(),
        driver=digest(Path(__file__)),
        reader=digest(Path(_ecsv_read.__file__)),
        facade=digest(Path(rastropy.__file__)),
        hash_seed=os.environ.get("PYTHONHASHSEED"),
    )


def cycle(role, mode, t, path):
    with rastropy.accelerate_ecsv() if role == "rastropy" else nullcontext():
        if mode == "cycle" and t.write(path, format="ascii.ecsv", overwrite=True) is not None:
            raise RuntimeError("Unexpected return from Table.write")
        return Table.read(path, format="ascii.ecsv")


def fingerprint(path):
    return [path.stat().st_size, digest(path)]


def trace():
    rows = ascii.get_read_trace()
    assert len(rows) == 1
    row = rows[0]
    assert row["reader_cls"] is Ecsv and row["kwargs"]["reader_cls"] is Ecsv
    assert set(row) == {"kwargs", "reader_cls", "status"}
    return dict(
        status=row["status"],
        reader="Ecsv",
        arguments={k: v for k, v in row["kwargs"].items() if k != "reader_cls"},
    )


def restored(t):
    ref = t.copy()
    for k in ("mag", "magerr"):
        c = ref[k]
        np.asarray(c)[c.mask] = 0
    return state(ref)


def check(loaded, t, path, source, readback, expected):
    assert type(loaded) is type(t) is Table
    assert not loaded.masked and loaded.colnames == t.colnames and len(t) == len(loaded)
    assert "write" not in vars(EcsvData) and "read" not in vars(Ecsv)
    assert state(t) == source and state(loaded) == readback
    assert fingerprint(path) == expected
    for col in loaded.itercols():
        assert col.description is None and col.format is None and not col.meta
    return trace()


def run(folder, catalog, case, half, output):
    if not __debug__:
        raise RuntimeError("Enable assertions to collect evidence.")
    old = runtime()
    assert old["cpu"] == [1 + half] and set(old["threads"].values()) == {"1"}
    assert old["hash_seed"] == "0" and old["astropy"] == "7.2.4" and old["numpy"] == "2.5.5"
    spec = next(
        row
        for row in map(json.loads, (STUDY / "oracle.jsonl").read_text().splitlines())
        if row["case"] == case
    )
    n = spec["n"]
    src = catalog / (case + ".ecsv")
    assert fingerprint(src) == spec["output"]
    with (
        output.open("x") as log,
        warnings.catch_warnings(),
        tempfile.TemporaryDirectory(dir=output.parent) as tmp,
    ):
        warnings.simplefilter("error")

        def emit(**kw):
            print(json.dumps(kw), file=log, flush=True)

        emit(identity=old, case=case, half=half, n=n)
        a, b, _ = tables(folder, n)
        del _
        inputs = dict(zip(ROLES, [a, b, a.copy()], strict=True))
        source = state(a)
        assert all(state(t) == source for t in inputs.values())
        assert int(a["mag"].mask.sum()) == spec["mask"]
        readback = restored(a)
        path = Path(tmp) / "output.ecsv"
        warm = Path(tmp) / "warm.ecsv"
        warm.touch()
        path.touch()
        # One warm cycle per role with a shared reference fingerprint.
        warm_state = state(a[:8192])
        warm_expected = restored(a[:8192])
        warm_digest = observed = None
        for role, orig in inputs.items():
            short = orig[:8192]
            with rastropy.capture_dispatch() as counts:
                got = cycle(role, "cycle", short, warm)
            assert counts == ({READER: 1, WRITER: 1} if role == "rastropy" else {})
            if warm_digest is None:
                warm_digest = fingerprint(warm)
            row = check(got, short, warm, warm_state, warm_expected, warm_digest)
            if observed is None:
                observed = row
            assert row == observed
            del got
        emit(source=source, readback=readback, trace=observed, warm=warm_digest)

        for mode in MODES:
            target = src if mode == "read" else path
            with rastropy.capture_dispatch() as counts:
                got = cycle("rastropy", mode, inputs["rastropy"], target)
            assert counts == ({READER: 1} if mode == "read" else {READER: 1, WRITER: 1})
            assert (
                check(got, inputs["rastropy"], target, source, readback, spec["output"]) == observed
            )
            del got
            emit(
                gate=mode,
                dispatch=[[*k, n] for k, n in sorted(counts.items())],
                output=spec["output"],
            )
            for turn in range(3):
                for role in order(half, turn):
                    t = inputs[role]
                    gc.collect()
                    cpu0 = time.process_time_ns()
                    start = time.perf_counter_ns()
                    got = cycle(role, mode, t, target)
                    stop = time.perf_counter_ns()
                    cpu = time.process_time_ns() - cpu0
                    assert check(got, t, target, source, readback, spec["output"]) == observed
                    del got
                    emit(
                        mode=mode,
                        turn=turn,
                        role=role,
                        start=start,
                        end=stop,
                        cpu_ns=cpu,
                        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                        output=spec["output"],
                    )
        assert runtime() == old and fingerprint(src) == spec["output"]
        emit(complete=old)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--case", choices=SIZES, required=True)
    parser.add_argument("--half", type=int, choices=(0, 1), required=True)
    opts = parser.parse_args()
    run(opts.input, opts.catalog, opts.case, opts.half, opts.output)
