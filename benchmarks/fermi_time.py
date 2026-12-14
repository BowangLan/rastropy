"""Real Fermi LAT arrival times. Run with the pinned Gammapy consumer profile."""

import argparse
import gc
import hashlib
import json
import os
import platform
import resource
import sys
import time
import warnings
from contextlib import nullcontext
from pathlib import Path

import astropy
import erfa
import gammapy
import numpy as np
from astropy import units as u
from astropy.io import fits
from astropy.table import Table
from astropy.time import Time, core, formats, utils
from astropy.utils import iers
from gammapy.data import EventList, event_list
from gammapy.utils import time as gt

FILENAME = "events.fits"
HASH = "d3454db4acd144c19da2a9c538e20f6b30bcd7f0766b62ad3fd3cf0fd93427b0"
TIERS = {"medium": 100_000, "large": 1_000_000, "super": 3_776_789}
PIVOT = 2_230_311
CASES = ("prepare", "utc", "tai", "pipeline")
ORDER = ("012", "120", "201", "210", "102", "021")
ROLES = ("astropy", "control", "rastropy")
OLD = Time._set_scale, core.day_frac, formats.day_frac, utils.day_frac
LIMITS = ("2016-12-31T23:00:00", "2017-01-01T01:00:00")


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def identity(folder, lib):
    assert (Time._set_scale, core.day_frac, formats.day_frac, utils.day_frac) == OLD
    assert sha(folder / FILENAME) == HASH and not iers.conf.auto_download
    if lib is None:
        assert "rastropy" not in sys.modules
    return dict(
        input=HASH,
        python=platform.python_version(),
        astropy=astropy.__version__,
        numpy=np.__version__,
        gammapy=gammapy.__version__,
        erfa=erfa.__version__,
        leap_seconds=erfa.leap_seconds.get().tolist(),
        driver=sha(__file__),
        event_reader=sha(event_list.__file__),
        time_helper=sha(gt.__file__),
        native=None if lib is None else sha(lib._native.__file__),
        adapter=None if lib is None else sha(lib.time._scales.__file__),
        cpu=sorted(os.sched_getaffinity(0)),
        seed=os.getenv("PYTHONHASHSEED"),
        threads={
            k: os.getenv(k + "_NUM_THREADS") for k in ("OMP", "MKL", "OPENBLAS", "RAYON", "NUMEXPR")
        },
        errors=np.geterr(),
    )


def window(tier):
    n = TIERS[tier]
    start = 0 if tier == "super" else PIVOT - n // 2
    return slice(start, start + n)


def times(hdu, rows):
    met = u.Quantity(rows["TIME"].astype("float64"), "second")
    return gt.time_ref_from_dict(hdu.header), met


def load(folder, tier, case):
    with fits.open(folder / FILENAME) as hdus:
        hdu = hdus["EVENTS"]
        origin, met = times(hdu, hdu.data[window(tier)])
    if case == "prepare":
        return origin, met
    tt = origin + met
    return tt if case == "utc" else tt.utc.copy()


def compute(folder, tier, case, data):
    if case == "prepare":
        return data[0] + data[1]
    if case != "pipeline":
        return getattr(data, case)
    with fits.open(folder / FILENAME) as hdus:
        hdu = hdus["EVENTS"]
        rows = hdu.data[window(tier)]
        origin, met = times(hdu, rows)
        utc = (origin + met).utc
        table = Table(
            {
                "TIME": utc,
                "RA": rows["RA"] * u.deg,
                "DEC": rows["DEC"] * u.deg,
                "ENERGY": rows["ENERGY"] * u.MeV,
                "RUN_ID": rows["RUN_ID"],
                "EVENT_ID": rows["EVENT_ID"],
            }
        )
    events = EventList(table)
    return events.select_time(Time(list(LIMITS), format="isot", scale="utc"))


def array(a):
    return dict(
        cls=type(a).__name__,
        shape=list(a.shape),
        dtype=a.dtype.str,
        strides=list(a.strides),
        flags=a.flags.num,
        base=type(a.base).__name__,
        unit=str(getattr(a, "unit", None)),
        sha256=hashlib.sha256(np.asarray(a).tobytes()).hexdigest(),
    )


def observe(data):
    if data is None:
        return None
    if type(data) is tuple:
        return dict(origin=observe(data[0]), met=array(data[1]))
    if type(data) is EventList:
        return dict(
            cls="EventList",
            table=type(data.table).__name__,
            names=data.table.colnames,
            clock=observe(data.time),
            columns={k: array(data.table[k]) for k in data.table.colnames if k != "TIME"},
        )
    assert type(data) is Time and not data.masked and data.location is None
    return dict(
        cls="Time",
        scale=data.scale,
        fmt=data.format,
        precision=data.precision,
        in_subfmt=data.in_subfmt,
        out_subfmt=data.out_subfmt,
        writeable=data.writeable,
        jd1=array(data._time.jd1),
        jd2=array(data._time.jd2),
        cache=list(data.cache),
    )


def call(folder, tier, case, data, role, turn, lib):
    prepared = case in ("utc", "tai")
    work = data.replicate() if prepared else data
    if prepared:
        assert "scale" not in work.cache
    with (
        warnings.catch_warnings(record=True) as seen,
        lib.capture_dispatch() if lib is not None and turn < 0 else nullcontext() as calls,
    ):
        warnings.simplefilter("always")
        cpu = time.process_time_ns()
        start = time.perf_counter_ns()
        with lib.accelerate_time_scales() if role == "rastropy" else nullcontext():
            result = compute(folder, tier, case, work)
        end = time.perf_counter_ns()
        used = time.process_time_ns() - cpu
    assert (Time._set_scale, core.day_frac, formats.day_frac, utils.day_frac) == OLD
    if prepared:
        assert result is getattr(work, case) and list(work.cache["scale"]) == [case]
        assert not result.writeable and not np.shares_memory(result._time.jd2, work._time.jd2)
    return dict(
        turn=turn,
        role=role,
        start=start,
        end=end,
        cpu_ns=used,
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        dispatch=None if calls is None else [[*k, n] for k, n in sorted(calls.items())],
        state=observe(result),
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
        from rastropy.time import _scales

        assert lib.time._scales is _scales and expected is not None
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
                data = load(folder, tier, case) if case != "pipeline" else None
                source = observe(data)
                emit(case=key, source=source)
                if expected is not None:
                    assert source == expected[key]["source"]
                for turn, role in plans[mode]:
                    gc.collect()
                    record = call(folder, tier, case, data, role, turn, lib)
                    emit(case=key, **record)
                    if expected is not None:
                        for k in ("state", "warnings"):
                            assert record[k] == expected[key][k], (
                                key,
                                k,
                                record[k],
                                expected[key][k],
                            )
                    if turn < 0 and lib is not None:
                        assert bool(record["dispatch"]) == (role == "rastropy"), (
                            key,
                            role,
                            record["dispatch"],
                        )
                assert observe(data) == source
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
