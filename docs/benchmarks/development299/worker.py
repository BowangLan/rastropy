"""One interpreter per visit. Do not time output hashing or downloads."""

import gc
import hashlib
import json
import os
import resource
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import astropy.units as u
import numpy as np
from astropy.io import fits
from astropy.table import Table
from astropy.units.format import FITS, Generic
from study import ARMS, CASES, HERE, paths, require, sha


def unit(v):
    if isinstance(v, u.UnrecognizedUnit) or v is None:
        return type(v).__name__, str(v)
    return (type(v).__name__, str(v), repr(v.scale), [b.name for b in v.bases], list(v.powers))


def array(a):
    a = np.asanyarray(a)
    require(not a.dtype.hasobject, "unexpected object data")
    return a.shape, a.dtype.str, a.strides, a.flags.num, hashlib.sha256(a.tobytes()).hexdigest()


def table(t):
    metadata = []
    for key, value in t.meta.items():
        if value is fits.card.UNDEFINED:
            metadata.append((key, "fits.card.UNDEFINED"))
        else:
            require(type(value) in (str, int, float, bool), "unhandled metadata")
            metadata.append((key, type(value).__name__, repr(value)))
    return (
        len(t),
        metadata,
        [
            (
                k,
                type(c).__name__,
                unit(c.unit),
                array(c),
                array(np.ma.getmaskarray(c)),
                c.info.description,
                c.info.format,
            )
            for k, c in t.columns.items()
        ],
    )


def parse(literals):
    result = []
    for word in literals:
        try:
            result.append(u.Unit(word))
        except ValueError as error:
            result.append(("ValueError", str(error)))
    return result


def bindings():
    return tuple((c._do_parse, c._did_you_mean_units) for c in (Generic, FITS))


def visit(out, arm, gate):
    require(arm in ARMS and "rastropy" not in sys.modules, "stock imports")
    files, catalog = paths(out)
    words = [r[3] for r in json.loads((HERE / "literals.json").read_bytes())]
    baseline = parse(words)
    valid = [s for s, result in zip(words, baseline, strict=True) if isinstance(result, u.UnitBase)]
    require(len(words) == 102 and len(valid) > 0, "literal inventory")
    header = []
    for path in files:
        with fits.open(path) as hdus:
            header.extend(c.unit for c in hdus[1].columns if c.unit)
    FITS.parse("cm s-1")
    actions = {
        "literals": lambda: parse(words),
        "valid": lambda: parse(valid * 32),
        "headers": lambda: [u.Unit(s, format="fits", parse_strict="silent") for s in header],
        "quarter": lambda: [Table.read(files[0], hdu=1)],
        "eight": lambda: [Table.read(path, hdu=1) for path in files[:8]],
        "seventeen": lambda: [Table.read(path, hdu=1) for path in files],
        "sdss": lambda: [Table.read(catalog, hdu=1)],
    }
    before = bindings()
    active = arm == "current"
    native = None
    if active:
        import rastropy as rt
        from rastropy import _native

        require(_native.build_info()["profile"] == "release", "release")
        native = sha(Path(_native.__file__))
    rows = {}
    for case in CASES:
        gc.collect()
        with (
            warnings.catch_warnings(record=True) as caught,
            rt.capture_dispatch() if active and gate else nullcontext() as calls,
        ):
            warnings.simplefilter("always")
            start_cpu = time.process_time_ns()
            start = time.perf_counter_ns()
            with rt.accelerate_unit_parsing() if active else nullcontext():
                result = actions[case]()
            wall = time.perf_counter_ns() - start
            cpu = time.process_time_ns() - start_cpu
        require(bindings() == before, "binding restore")
        read_tables = isinstance(result[0], Table)
        observed = [
            table(v) if read_tables else v if isinstance(v, tuple) else unit(v) for v in result
        ]
        messages = [
            (w.category.__name__, str(w.message), Path(w.filename).name, w.lineno) for w in caught
        ]
        raw = json.dumps([observed, messages], separators=(",", ":"), allow_nan=False).encode()
        rows[case] = dict(
            cpu=cpu,
            wall=wall,
            restored=True,
            sha256=hashlib.sha256(raw).hexdigest(),
            calls={"|".join(k): v for k, v in (calls or {}).items()},
            size=sum(map(len, result)) if read_tables else len(result),
            warnings=len(messages),
            failures=sum(isinstance(v, tuple) for v in result),
        )
        del result, observed, raw
    return dict(
        arm=arm,
        native=native,
        gate=gate,
        rows=rows,
        cpus=sorted(os.sched_getaffinity(0)),
        versions=[astropy.__version__, np.__version__],
        rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


if __name__ == "__main__":
    directory, arm, mode, path = sys.argv[1:]
    record = visit(Path(directory), arm, mode == "gate")
    with Path(path).open("x") as stream:
        json.dump(record, stream, allow_nan=False)
