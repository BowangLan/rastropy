"""Paired public ECSV export from the frozen, masked ZTF DR24 visit catalog.

Run with python -m benchmarks.ecsv. Each half uses three balanced permutations.
The driver performs no download, warm-up selection or automatic replacement.
"""

from __future__ import annotations

import argparse
import gc
import hashlib
import io
import json
import os
import platform
import resource
import sys
import time
import warnings
from pathlib import Path

import astropy
import numpy as np
from astropy.io.ascii.ecsv import EcsvData
from astropy.table import MaskedColumn, Table

import rastropy
from rastropy import _native
from rastropy.table import Table as Candidate
from rastropy.table import _ecsv

STUDY = Path(__file__).resolve().parents[1] / "docs/benchmarks/development230"
ROLES = ("astropy", "control", "rastropy")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def identity():
    return dict(
        cpu=sorted(os.sched_getaffinity(0)),
        python=platform.python_version(),
        astropy=astropy.__version__,
        numpy=np.__version__,
        rastropy=rastropy.__version__,
        native=digest(Path(_native.__file__)),
        adapter=digest(Path(_ecsv.__file__)),
        table=digest(Path(sys.modules[Candidate.__module__].__file__)),
        benchmark=digest(Path(__file__)),
        input=digest(STUDY / "input.json"),
        oracle=digest(STUDY / "oracle.jsonl"),
        threads={
            k: os.environ.get(k)
            for k in (
                "MKL_NUM_THREADS",
                "OMP_NUM_THREADS",
                "OPENBLAS_NUM_THREADS",
                "NUMEXPR_NUM_THREADS",
                "RAYON_NUM_THREADS",
            )
        },
    )


def tables(folder, n):
    cols = {}
    for name, row in json.loads((STUDY / "input.json").read_bytes()).items():
        a = np.load(folder / (name + ".npy"), allow_pickle=False)
        assert a.dtype.str == row["dtype"] and list(a.shape) == row["shape"]
        assert hashlib.sha256(a.tobytes()).hexdigest() == row["sha256"]
        cols[name] = a[:n]
    mask = cols.pop("mask")
    for key in ("mag", "magerr"):
        cols[key] = MaskedColumn(cols[key], mask=mask, unit="mag")
    return [cls(cols) for cls in (Table, Table, Candidate)]


def state(t):
    cols = []
    for k in t.colnames:
        c = t[k]
        assert c.info.name == k and c.parent_table is t
        mask = c.mask.tobytes() if type(c) is MaskedColumn else b""
        cols.append(
            [
                k,
                type(c).__name__,
                c.dtype.str,
                str(c.unit),
                list(c.strides),
                c.flags.num,
                hashlib.sha256(np.asarray(c).tobytes()).hexdigest(),
                hashlib.sha256(mask).hexdigest(),
            ]
        )
    assert not t.meta and not t.indices
    return cols


def export(t):
    stream = io.StringIO()
    if t.write(stream, format="ascii.ecsv") is not None:
        raise ValueError("the writer returned a result")
    return stream.getvalue()


def fingerprint(text):
    return [len(text), hashlib.sha256(text.encode()).hexdigest()]


def order(half, turn):
    base = ROLES if half == 0 else ROLES[::-1]
    return base[turn:] + base[:turn]


def run(folder, case, half, output):
    if not __debug__:
        raise RuntimeError("Assertions required")
    oracle = {
        row["case"]: row
        for row in map(json.loads, (STUDY / "oracle.jsonl").read_bytes().splitlines())
    }[case]
    initial = identity()
    assert len(initial["cpu"]) == 1 and set(initial["threads"].values()) == {"1"}
    assert initial["astropy"] == "7.2.4" and initial["numpy"] == "2.5.5"
    assert "write" not in vars(EcsvData)
    with output.open("x") as log, warnings.catch_warnings():
        warnings.simplefilter("error")

        def emit(**kw):
            print(json.dumps(kw), file=log, flush=True)

        emit(identity=initial, case=case, half=half, n=oracle["n"])
        inputs = dict(zip(ROLES, tables(folder, oracle["n"]), strict=True))
        original = state(inputs["astropy"])
        assert all(
            state(t) == original and int(t["mag"].mask.sum()) == oracle["mask"]
            for t in inputs.values()
        )
        # Warm exactly 8192 real rows on each route. Full reference hashes
        # are from a separate pass over each exact size, not a smaller sample.
        warm = None
        for role, t in inputs.items():
            with rastropy.capture_dispatch() as calls:
                check = fingerprint(export(t[:8192]))
            if warm is None:
                warm = check
            assert check == warm
            expected = {("table.write.ecsv", "rust", "scalar rows"): 1}
            assert calls == (expected if role == "rastropy" else {})
        with rastropy.capture_dispatch() as calls:
            check = fingerprint(export(inputs["rastropy"]))
        assert check == oracle["output"] and calls == expected
        assert state(inputs["rastropy"]) == original
        emit(gate=check, source=original, warm=warm, dispatch=[[*k, n] for k, n in calls.items()])
        for turn in range(3):
            for role in order(half, turn):
                gc.collect()
                cpu0 = time.process_time_ns()
                start = time.perf_counter_ns()
                out = export(inputs[role])
                end = time.perf_counter_ns()
                cpu1 = time.process_time_ns()
                check = fingerprint(out)
                del out
                assert check == oracle["output"] and state(inputs[role]) == original
                assert "write" not in vars(EcsvData)
                emit(
                    turn=turn,
                    role=role,
                    start=start,
                    end=end,
                    cpu_ns=cpu1 - cpu0,
                    output=check,
                    peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                )
        assert identity() == initial
        emit(complete=initial)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--case", choices=["medium", "large", "super"], required=True)
    ap.add_argument("--half", type=int, choices=[0, 1], required=True)
    opts = ap.parse_args()
    run(opts.input, opts.case, opts.half, opts.output)
