"""One interpreter per visit. Do not time output hashing or downloads."""

import gc
import hashlib
import json
import os
import resource
import sys
import time
import warnings
from contextlib import ExitStack, nullcontext
from pathlib import Path

import astropy
import astropy.units as u
import numpy as np
from astropy.io import fits
from astropy.table import Table
from astropy.units.format import FITS, Generic
from study import ARMS, CASES, paths, require, sha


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


def snapshots(cards, results):
    def field(v):
        return (type(v).__name__, "undefined" if v is fits.card.UNDEFINED else repr(v))

    return [
        ([field(x) for x in fields], [(k, field(v)) for k, v in vars(c).items()])
        for c, fields in zip(cards, results, strict=True)
    ]


def bindings():
    return (
        fits.Card.__getitem__,
        fits.Header.fromstring,
        fits.ColDefs._init_from_table,
        *((c._do_parse, c._did_you_mean_units) for c in (Generic, FITS)),
    )


def visit(out, arm, gate):
    require(arm in ARMS and "rastropy" not in sys.modules, "stock imports")
    files, catalog = paths(out)
    cards = []
    for path in files:
        with fits.open(path) as hdus:
            for hdu in hdus:
                cards.extend(fits.Card.fromstring(c.image) for c in hdu.header.cards)
    FITS.parse("cm s-1")
    actions = {
        "metadata": lambda: list(map(tuple, cards)),
        "quarter": lambda: [Table.read(files[0], hdu=1)],
        "eight": lambda: [Table.read(path, hdu=1) for path in files[:8]],
        "seventeen": lambda: [Table.read(path, hdu=1) for path in files],
        "sdss": lambda: [Table.read(catalog, hdu=1)],
    }
    before = bindings()
    active = arm in ("previous", "current")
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
            with ExitStack() as stack:
                if active:
                    stack.enter_context(rt.accelerate_unit_parsing())
                    stack.enter_context(rt.accelerate_fits())
                if arm == "current":
                    stack.enter_context(rt.accelerate_fits_cards())
                result = actions[case]()
            wall = time.perf_counter_ns() - start
            cpu = time.process_time_ns() - start_cpu
        require(bindings() == before, "binding restore")
        read_tables = isinstance(result[0], Table)
        observed = [table(t) for t in result] if read_tables else snapshots(cards, result)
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
