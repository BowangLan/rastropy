"""Balanced, four-process comparison of file-to-table and file-to-file FITS work."""

import ctypes
import gc
import json
import os
import resource
import subprocess
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

from benchmarks import fermi_flags as f
from docs.benchmarks.development275.schedule import ROOT, host, orders, require, sha
from examples import fermi_flags as example

HERE = Path(__file__).resolve().parent
PRIOR = "0285519b5946b81b3dd98f902dba5591952b77d8"
ARMS = ("stock", "control", "previous", "current")
BLOCKS = {"medium": 4, "large": 3, "super": 2}
CASES = ("table", "product")
SOURCES = (
    "Cargo.lock",
    "Cargo.toml",
    "build.rs",
    "pyproject.toml",
    "uv.lock",
    "rust/src/lib.rs",
    "rust/src/fits_bits.rs",
    "rust/src/fits_image.rs",
    "src/rastropy/__init__.py",
    "src/rastropy/_fits_bits.py",
    "src/rastropy/_fits_image.py",
    "src/rastropy/_fits_text.py",
    "src/rastropy/_config.py",
    "benchmarks/fermi_flags.py",
    "examples/fermi_flags.py",
    "docs/benchmarks/development275/schedule.py",
    "docs/benchmarks/development276/fetch.py",
    "docs/benchmarks/development288/run.py",
    "docs/benchmarks/development288/measure.sh",
    "docs/benchmarks/development288/METHOD.md",
)


def canonical(v):
    return json.dumps(v, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def route(tier, arm, case):
    if arm in ("stock", "control"):
        return {}
    table = case == "table"
    counts = {"fits.header": 3 if tier == "super" and table else 2}
    if arm == "current":
        counts["fits.unpack_bits"] = 2 if table else 4
        if not table:
            counts["fits.pack_bits"] = 4
    return counts


def worker(out, tier, path, arm):
    import astropy
    import numpy
    from astropy.io.fits import fitsrec
    from astropy.table import Table

    scope = audit = nullcontext
    binary = None
    if arm in ("current", "previous"):
        import rastropy
        from rastropy import _native

        src = Path(_native.__file__).resolve()
        require(src.parent == (out / arm / "rastropy").resolve(), "installation")
        require(_native.build_info()["profile"] == "release", "release build")
        require(hasattr(_native, "fits_bits") == (arm == "current"), "arm")
        scope, audit = rastropy.accelerate_fits, rastropy.capture_dispatch
        binary = sha(src)
    else:
        require("rastropy" not in sys.modules, "stock imports")
    truth = json.loads((out / tier / "truth.json").read_bytes())
    info = dict(
        binary=binary,
        astropy=astropy.__version__,
        numpy=numpy.__version__,
        input=f.checksum(path),
        column=sha(Path(fitsrec.__file__).with_name("column.py")),
        record=sha(Path(fitsrec.__file__)),
    )
    original = fitsrec._unwrapx, fitsrec._wrapx
    trim = ctypes.CDLL(None).malloc_trim
    print(canonical(info).decode(), flush=True)
    for cmd in sys.stdin:
        if cmd.strip() == "end":
            return
        results = {}
        for name in CASES:
            target = out / tier / (arm + ".fits") if name == "product" else None
            gc.collect()
            trim(0)
            with warnings.catch_warnings(record=True) as seen, audit() as counts:
                warnings.simplefilter("always")
                cpu = time.process_time_ns()
                begin = time.perf_counter_ns()
                with scope():
                    if target is None:
                        value = Table.read(path, hdu="EVENTS", format="fits", memmap=True)
                    else:
                        value = example.select(path)
                        split = time.perf_counter_ns()
                        example.write(value, target)
                end = time.perf_counter_ns()
                elapsed = time.process_time_ns() - cpu
            require(original == (fitsrec._unwrapx, fitsrec._wrapx), "scope restoration")
            dispatch = {}
            for (op, backend, _), n in (counts or {}).items():
                require(backend == "rust" and op not in dispatch, "unexpected route")
                dispatch[op] = n
            require(dispatch == route(tier, arm, name), "dispatch")
            require(binary or "rastropy" not in sys.modules, "stock import")
            state = f.observe(value, target, tier, truth)
            state["warnings"] = [[w.category.__name__, str(w.message)] for w in seen]
            del value
            if target is not None:
                target.unlink()
            results[name] = dict(
                observation=state,
                route=dispatch,
                wall=end - begin,
                cpu=elapsed,
                select=split - begin if target is not None else None,
                rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            )
        gc.collect()
        trim(0)
        print(canonical(results).decode(), flush=True)


def receive(proc):
    line = proc.stdout.readline()
    if not line:
        raise RuntimeError(f"worker stopped ({proc.wait()})")
    return json.loads(line)


def run(out, tier, source):
    import hashlib

    data = out / tier
    data.mkdir()
    path = f.prepare(source, data, tier)
    truth = f.raw_fields(path, tier)
    (data / "truth.json").write_bytes(canonical(truth))
    record = dict(
        tier=tier,
        previous=PRIOR,
        host=host(),
        gate={},
        truth=truth,
        input=f.checksum(path),
        processes={},
        sources={p: sha(ROOT / p) for p in SOURCES},
        samples=[],
    )
    children = {}

    def visit(arm):
        proc = children[arm]
        proc.stdin.write("go\n")
        proc.stdin.flush()
        result = receive(proc)
        require(set(result) == set(CASES), "case")
        for name, row in result.items():
            state = row.pop("observation")
            require(state == record["gate"].setdefault(name, state), "observed state changed")
            row["sha256"] = hashlib.sha256(canonical(state)).hexdigest()
        return result

    try:
        for arm in ARMS:
            pkg = str(ROOT)
            if arm in ("current", "previous"):
                pkg = str(out / arm) + os.pathsep + pkg
            proc = subprocess.Popen(
                [sys.executable, "-B", str(HERE / "run.py"), str(out), tier, str(path), arm],
                env=dict(os.environ, PYTHONPATH=pkg),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
            )
            children[arm] = proc
            record["processes"][arm] = receive(proc)
        record["warmup"] = {arm: visit(arm) for arm in ARMS}
        print(tier, "warmup verified", flush=True)
        for n, order in enumerate(orders(ARMS, BLOCKS[tier]), 1):
            record["samples"].append(dict(order=order, arms={arm: visit(arm) for arm in order}))
            print(tier, n, "verified", flush=True)
        for proc in children.values():
            proc.stdin.write("end\n")
            proc.stdin.flush()
            require(proc.wait(timeout=90) == 0, "exit")
    finally:
        for proc in children.values():
            if proc.poll() is None:
                proc.kill()
                proc.wait()
    require(f.checksum(path) == record["input"] and f.checksum(source) == f.SOURCE, "input changed")
    (data / "record.json").write_bytes(canonical(record))


if __name__ == "__main__":
    args = (Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3]).resolve())
    if len(sys.argv) == 5:
        worker(*args, sys.argv[4])
    else:
        run(*args)
