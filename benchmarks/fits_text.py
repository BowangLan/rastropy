"""Balanced FITS catalog text reads, flagging missing IDs, and numeric TABLE reads.

Run the supplied preparation script, then use python -m benchmarks.fits_text.
The same file paths and original Astropy aliases are used by all roles.
"""

import argparse
import gc
import hashlib
import json
import os
import platform
import resource
import tempfile
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
from astropy.io.fits import fitsrec
from astropy.io.fits import open as fits_open
from astropy.utils.compat import chararray

import rastropy
from rastropy import _fits_text, _native

HERE = Path(__file__).resolve().parents[1] / "docs/benchmarks/development232"
ROLES = ("astropy", "control", "rastropy")
PLAN = ("012", "120", "201", "210", "102", "021")
TIERS = ("medium", "large", "super")
MODES = ("names", "update", "numbers")
SAVED = (fitsrec.decode_ascii, fitsrec._ascii_encode, fitsrec.FITS_rec._convert_ascii)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def identity():
    return dict(
        cpu=sorted(os.sched_getaffinity(0)),
        python=platform.python_version(),
        numpy=np.__version__,
        astropy=astropy.__version__,
        rastropy=rastropy.__version__,
        native=sha(Path(_native.__file__)),
        adapter=sha(Path(_fits_text.__file__)),
        driver=sha(Path(__file__)),
        facade=sha(Path(rastropy.__file__)),
        inputs=sha(HERE / "inputs.jsonl"),
        seed=os.environ.get("PYTHONHASHSEED"),
        threads={
            k: os.environ.get(k)
            for k in (
                "OMP_NUM_THREADS",
                "OPENBLAS_NUM_THREADS",
                "MKL_NUM_THREADS",
                "NUMEXPR_NUM_THREADS",
                "RAYON_NUM_THREADS",
            )
        },
    )


def one(path, target, fields, mode, role):
    # chararray elements strip trailing spaces when indexed. This control
    # converts the raw fixed-width buffer to Unicode first, preserving them.
    with rastropy.accelerate_fits_text() if role == "rastropy" else nullcontext():
        with fits_open(path, memmap=True, character_as_bytes=role == "numpy") as h:
            d = h[1].data
            if role == "numpy":
                values = tuple(np.asarray(d[k]).astype("U").view(chararray) for k in fields)
            else:
                values = tuple(d[k] for k in fields)
            if mode == "update":
                values[0][::1024] = ""
                if h.writeto(target, overwrite=True) is not None:
                    raise RuntimeError("unexpected HDUList.writeto return")
    return values, d


def check(values, d, fields, mode, role, n, target):
    assert type(d) is fitsrec.FITS_rec and len(d) == n
    assert SAVED == (fitsrec.decode_ascii, fitsrec._ascii_encode, fitsrec.FITS_rec._convert_ascii)
    result = []
    for k, col in zip(fields, values, strict=True):
        assert type(col) is (np.ndarray if mode == "numbers" else chararray)
        assert col.shape == (n,) and col.flags.c_contiguous and col.flags.writeable
        if role != "numpy":
            assert d.field(k) is col and d._converted[k] is col
        else:
            assert k not in d._converted
        a = np.asarray(col)
        result.append(
            [
                k,
                a.dtype.str,
                list(a.strides),
                col.flags.num,
                type(col.base).__name__,
                hashlib.sha256(memoryview(a).cast("B")).hexdigest(),
            ]
        )
    return dict(
        fields=result, output=[target.stat().st_size, sha(target)] if mode == "update" else None
    )


def run(folder, tier, mode, logfile):
    if not __debug__:
        raise RuntimeError("Enable assertions for benchmarks.")
    case = tier + ("-ascii" if mode == "numbers" else "")
    spec = next(
        x
        for x in map(json.loads, (HERE / "inputs.jsonl").read_text().splitlines())
        if x["case"] == case
    )
    path = folder / (case + ".fits")
    fields = (
        ("KEY", "CODE", "VALUE")
        if mode == "numbers"
        else (("OBJECT", "BAND") if tier == "super" else ("SDSS_NAME",))
    )
    expected = {("fits.decode_ascii", "rust", "fixed width"): len(fields)}
    if mode == "numbers":
        expected = {("fits.ascii_numbers", "rust", "fixed width"): 3}
    if mode == "update":
        expected[("fits.encode_ascii", "rust", "fixed width")] = len(fields)
    env = identity()
    assert env["cpu"] == [2] and set(env["threads"].values()) == {"1"} and env["seed"] == "0"
    assert path.stat().st_size == spec["bytes"] and sha(path) == spec["sha256"]
    with (
        logfile.open("x") as log,
        tempfile.TemporaryDirectory(dir=logfile.parent) as tmp,
        warnings.catch_warnings(),
    ):
        warnings.simplefilter("error")
        target = Path(tmp) / "result.fits"
        target.touch()

        def emit(**r):
            print(json.dumps(r), file=log, flush=True)

        emit(identity=env, tier=tier, mode=mode, file=spec)

        def call(role, turn):
            gc.collect()
            with rastropy.capture_dispatch() if turn < 0 else nullcontext() as calls:
                cpu = time.process_time_ns()
                start = time.perf_counter_ns()
                values, d = one(path, target, fields, mode, role)
                stop = time.perf_counter_ns()
                elapsed = time.process_time_ns() - cpu
            if turn < 0:
                assert calls == (expected if role == "rastropy" else {}), calls
            observed = check(values, d, fields, mode, role, spec["n"], target)
            del values, d
            emit(
                role=role,
                turn=turn,
                start=start,
                end=stop,
                cpu_ns=elapsed,
                peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                dispatch=None if calls is None else [[*k, v] for k, v in sorted(calls.items())],
                state=observed,
            )
            return observed

        baseline = call("astropy", -1)
        for role in ("control", "rastropy"):
            assert call(role, -1) == baseline
        for turn, order in enumerate(PLAN):
            for i in order:
                assert call(ROLES[int(i)], turn) == baseline
        # A separate paired comparison with explicit bytes and a NumPy cast.
        if mode == "names":
            for role in ("numpy", "rastropy"):
                assert call(role, -2) == baseline
            for turn in range(6, 12):
                for role in ("numpy", "rastropy") if turn % 2 == 0 else ("rastropy", "numpy"):
                    assert call(role, turn) == baseline
        assert identity() == env and sha(path) == spec["sha256"]
        emit(complete=env)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("tier", choices=TIERS)
    p.add_argument("mode", choices=MODES)
    p.add_argument("logfile", type=Path)
    a = p.parse_args()
    run(a.folder, a.tier, a.mode, a.logfile)
