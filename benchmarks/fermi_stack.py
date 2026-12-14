"""Stack observed Fermi photon runs, including a Gammapy analysis from FITS."""

import argparse
import gc
import hashlib
import json
import logging
import os
import platform
import resource
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import gammapy
import numpy as np
from astropy import units as u
from astropy.io import fits
from astropy.table import Table, operations, vstack
from astropy.time import Time, core
from astropy.utils import iers
from gammapy.data import EventList, event_list
from gammapy.utils import time as gt

FILENAME = "events.fits"
HASH = "d3454db4acd144c19da2a9c538e20f6b30bcd7f0766b62ad3fd3cf0fd93427b0"
TIERS = {"medium": 100_000, "large": 1_000_000, "super": 3_776_789}
CASES = ("numeric", "time", "events", "pipeline")
ROLES = ("astropy", "control", "rastropy")
ORDER = ("012", "120", "201", "210", "102", "021")
ENERGY = [1, 100] * u.GeV
OLD = operations._vstack


class Logs(logging.Handler):
    def __init__(self):
        super().__init__()
        self.entries = []

    def emit(self, record):
        self.entries.append([record.name, record.levelname, record.getMessage()])


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def identity(folder, lib):
    assert operations._vstack is OLD and event_list.vstack_tables is vstack
    assert sha(folder / FILENAME) == HASH and not iers.conf.auto_download
    if lib is None:
        assert "rastropy" not in sys.modules
    return dict(
        input=HASH,
        python=platform.python_version(),
        astropy=astropy.__version__,
        numpy=np.__version__,
        gammapy=gammapy.__version__,
        driver=sha(__file__),
        operations=sha(operations.__file__),
        time=sha(core.__file__),
        consumer=sha(event_list.__file__),
        epoch=sha(gt.__file__),
        native=None if lib is None else sha(lib._native.__file__),
        adapter=None if lib is None else sha(lib.table._stack.__file__),
        cpu=sorted(os.sched_getaffinity(0)),
        seed=os.getenv("PYTHONHASHSEED"),
        threads={
            k: os.getenv(k + "_NUM_THREADS") for k in ("OMP", "MKL", "OPENBLAS", "RAYON", "NUMEXPR")
        },
        errors=np.geterr(),
    )


def prepare(folder, tier, case):
    with fits.open(folder / FILENAME) as hdus:
        hdu = hdus["EVENTS"]
        rows = hdu.data[: TIERS[tier]]
        ids = rows["RUN_ID"].astype("=i4")
        data = {}
        if case != "numeric":
            origin = gt.time_ref_from_dict(hdu.header)
            data["TIME"] = origin + u.Quantity(rows["TIME"], u.s)
        if case != "time":
            data.update(
                ENERGY=rows["ENERGY"] * u.MeV,
                RA=rows["RA"] * u.deg,
                DEC=rows["DEC"] * u.deg,
                RUN_ID=ids,
                EVENT_ID=rows["EVENT_ID"].astype("=i4"),
            )
        table = Table(data)
    cuts = [0, *(1 + np.flatnonzero(np.diff(ids))), len(table)]
    chunks = [table[i:j] for i, j in zip(cuts, cuts[1:])]
    return [EventList(t) for t in chunks] if case in ("events", "pipeline") else chunks


def tables(chunks):
    return [x.table if type(x) is EventList else x for x in chunks]


def array(a):
    return dict(
        dtype=a.dtype.str,
        shape=list(a.shape),
        strides=list(a.strides),
        flags=a.flags.num,
        base=type(a.base).__name__,
        sha256=hashlib.sha256(np.asarray(a)).hexdigest(),
    )


def table_state(t):
    columns = {}
    for k, c in t.columns.items():
        # Avoid materializing column meta or caches just by observing them.
        if type(c) is Time:
            cache = vars(c).get("cache", {})
            payload = dict(
                jd1=array(c._time.jd1),
                jd2=array(c._time.jd2),
                scale=c.scale,
                format=c.format,
                precision=c.precision,
                cache=sorted(cache),
                scale_aliases={k: v is c for k, v in cache.get("scale", {}).items()},
                location=str(c.location),
                mask=c.masked,
                writeable=c.writeable,
            )
        else:
            payload = dict(values=array(c), unit=str(c.unit), format=c.format)
        columns[k] = dict(
            cls=type(c).__name__,
            payload=payload,
            keys=sorted(vars(c)),
            parent=c.info.parent_table is t,
            name=c.info.name,
            description=c.info.description,
            meta=repr(vars(c).get("_meta") if type(c) is not Time else c.info.meta),
        )
    return dict(
        cls=type(t).__name__,
        keys=sorted(vars(t)),
        columns=columns,
        order=t.colnames,
        first=vars(t).get("_first_colname"),
        meta=repr(vars(t).get("_meta")),
        rows=len(next(iter(t.columns.values()))),
    )


def source(chunks):
    if chunks is None:
        return None
    entries = [table_state(t) for t in tables(chunks)]
    return dict(
        lengths=[x["rows"] for x in entries],
        initial=entries[0],
        final=entries[-1],
        digest=hashlib.sha256(json.dumps(entries, sort_keys=True).encode()).hexdigest(),
    )


def call(folder, tier, case, data, role, turn, lib, log):
    log.entries.clear()
    with (
        warnings.catch_warnings(record=True) as seen,
        lib.capture_dispatch() if lib is not None and turn < 0 else nullcontext() as calls,
    ):
        warnings.simplefilter("always")
        cpu = time.process_time_ns()
        start = time.perf_counter_ns()
        with lib.accelerate_vstack() if role == "rastropy" else nullcontext():
            if case == "pipeline":
                chunks = prepare(folder, tier, case)
                result = EventList.from_stack(chunks)
                selected = result.select_energy(ENERGY)
            elif case == "events":
                chunks = data
                result = EventList.from_stack(chunks)
                selected = None
            else:
                chunks = data
                result = vstack(data)
                selected = None
        end = time.perf_counter_ns()
        used = time.process_time_ns() - cpu
    assert operations._vstack is OLD
    out = result.table if type(result) is EventList else result
    assert len(out) == TIERS[tier] and out.meta == {}
    for chunk in tables(chunks):
        for name in out.colnames:
            a, b = out[name], chunk[name]
            if type(a) is Time:
                assert not np.shares_memory(a._time.jd1, b._time.jd1)
                assert not np.shares_memory(a._time.jd2, b._time.jd2)
            else:
                assert not np.shares_memory(a, b)
    state = dict(
        cls=type(result).__name__,
        output=table_state(out),
        logs=log.entries.copy(),
        source_after=source(chunks),
        selected=None if selected is None else table_state(selected.table),
    )
    return dict(
        turn=turn,
        role=role,
        start=start,
        end=end,
        cpu_ns=used,
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        dispatch=None if calls is None else [[*k, n] for k, n in sorted(calls.items())],
        state=state,
        warnings=[
            [x.category.__name__, str(x.message), Path(x.filename).name, x.lineno] for x in seen
        ],
    )


def run(folder, output, mode, expected=None):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    if mode == "reference":
        assert "rastropy" not in sys.modules
        lib = None
    else:
        import rastropy as lib
        from rastropy.table import _stack

        assert lib.table._stack is _stack and expected is not None
    log = Logs()
    event_list.log.addHandler(log)
    event_list.log.propagate = False
    event_list.log.setLevel(logging.WARNING)
    iers.conf.auto_download = False
    initial = identity(folder, lib)
    assert all(v == "1" for v in initial["threads"].values())
    assert initial["cpu"] == [2] and initial["seed"] == "0"
    plans = {
        "reference": [(-1, "astropy")],
        "gate": [(-1, "rastropy")],
        "measure": [(-1, r) for r in ROLES]
        + [(i, ROLES[int(j)]) for i, p in enumerate(ORDER) for j in p],
    }
    with output.open("x") as stream:

        def emit(**row):
            print(json.dumps(row), file=stream, flush=True)

        emit(mode=mode, identity=initial)
        for tier in TIERS:
            for case in CASES:
                key = tier + "_" + case
                print(mode, key, flush=True)
                data = None if case == "pipeline" else prepare(folder, tier, case)
                before = source(data)
                emit(case=key, source=before)
                if expected is not None:
                    assert before == expected[key]["source"]
                for turn, role in plans[mode]:
                    gc.collect()
                    record = call(folder, tier, case, data, role, turn, lib, log)
                    emit(case=key, **record)
                    if expected is not None:
                        for name in ("state", "warnings"):
                            assert record[name] == expected[key][name], (
                                key,
                                name,
                                record[name],
                                expected[key][name],
                            )
                    if turn < 0 and lib is not None:
                        routes = {
                            k.split(".")[-1]: n
                            for k, backend, _, n in record["dispatch"]
                            if backend == "rust"
                        }
                        required = {"vstack": 1}
                        assert routes == (required if role == "rastropy" else {}), (
                            key,
                            role,
                            routes,
                        )
                del data
                emit(done=key)
        final = identity(folder, lib)
        assert final == initial
        emit(complete=final)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("mode", choices=["reference", "gate", "measure"])
    p.add_argument("--expected", type=Path)
    a = p.parse_args()
    run(a.folder, a.output, a.mode, json.loads(a.expected.read_bytes()) if a.expected else None)
