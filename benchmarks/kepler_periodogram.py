"""Measure Astropy and Lightkurve Lomb-Scargle searches on Kepler-69."""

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
import lightkurve as lk
import numpy as np
from astropy import units as u
from astropy.timeseries import LombScargle
from astropy.timeseries.periodograms.lombscargle.implementations import fastchi2_impl, main, utils
from astropy.utils import iers

INPUT = Path(__file__).resolve().parents[1] / "docs/benchmarks/development211/notebook/data.json"
PINS = {k: v for k, v in json.loads(INPUT.read_bytes()).items() if k.endswith("_llc.fits")}
TIERS = {"medium": 1, "large": 5, "super": 17}
CASES = {"single": 1, "double": 2, "four": 4, "pipeline": 2}
ORDER = ("012", "120", "201", "210", "102", "021")
ROLES = ("astropy", "control", "rastropy")
LIMITS = dict(samples_per_peak=5, minimum_frequency=0.1 / u.day, maximum_frequency=12 / u.day)


def methods():
    return main.METHODS["fastchi2"], utils.extirpolate


OLD = methods()


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def identity(folder, lib):
    assert len(PINS) == 17 and {k: sha(folder / k) for k in PINS} == PINS
    assert methods() == OLD and not iers.conf.auto_download
    if lib is None:
        assert "rastropy" not in sys.modules
    return dict(
        input=sha(INPUT),
        python=platform.python_version(),
        astropy=astropy.__version__,
        numpy=np.__version__,
        lightkurve=lk.__version__,
        driver=sha(__file__),
        method=sha(fastchi2_impl.__file__),
        utils=sha(utils.__file__),
        consumer=sha(Path(lk.__file__).with_name("periodogram.py")),
        native=None if lib is None else sha(lib._native.__file__),
        adapter=None if lib is None else sha(lib._lomb_scargle.__file__),
        cpu=sorted(os.sched_getaffinity(0)),
        seed=os.getenv("PYTHONHASHSEED"),
        threads={
            k: os.getenv(k + "_NUM_THREADS") for k in ("OMP", "MKL", "OPENBLAS", "RAYON", "NUMEXPR")
        },
        errors=np.geterr(),
    )


def load(folder, tier):
    files = sorted(PINS)[: TIERS[tier]]
    return lk.LightCurveCollection([lk.read(str(folder / k)) for k in files]).stitch().remove_nans()


def prepare(folder, tier, case):
    lc = load(folder, tier)
    ls = LombScargle(lc.time, lc.flux, lc.flux_err, nterms=CASES[case])
    assert np.isfinite(ls.y).all() and np.all(ls.dy.value > 0)
    return ls


def compute(folder, tier, case, data):
    if case == "pipeline":
        lc = load(folder, tier)
        f = LombScargle(lc.time, lc.flux).autofrequency(**LIMITS)
        pg = lc.to_periodogram(frequency=f, ls_method="fastchi2", nterms=2)
        return pg.frequency, pg.power, pg.period_at_max_power, lc, pg
    f, p = data.autopower(**LIMITS)
    return f, p, 1 / f[p.argmax()], None, None


def array(a):
    return dict(
        cls=type(a).__name__,
        dtype=a.dtype.str,
        shape=list(a.shape),
        strides=list(a.strides),
        flags=a.flags.num,
        base=type(a.base).__name__,
        unit=str(a.unit),
        sha256=hashlib.sha256(np.asarray(a).tobytes()).hexdigest(),
    )


def source(ls):
    if ls is None:
        return None
    return dict(
        n=len(ls.t),
        scale=ls.t.scale,
        format=ls.t.format,
        relative=array(ls._trel),
        flux=array(ls.y),
        error=array(ls.dy),
        terms=ls.nterms,
        normalization=ls.normalization,
        fit_mean=ls.fit_mean,
        center=ls.center_data,
        keys=list(vars(ls)),
    )


def observe(result):
    f, p, period, lc, pg = result
    assert f.size == p.size > 0 and np.isfinite(p).all()
    peak = int(p.argmax())
    assert period.to_value(u.day) == (1 / f[peak]).to_value(u.day)
    return dict(
        frequency=array(f),
        power=array(p),
        peak=peak,
        days=float(period.to_value(u.day)),
        maximum=float(p.value[peak]),
        count=len(f),
        consumer=None
        if pg is None
        else dict(
            cls=type(pg).__name__,
            target=str(pg.targetid),
            label=str(pg.label),
            curve=type(lc).__name__,
            rows=len(lc),
            cadence=hashlib.sha256(np.asarray(lc.cadenceno).tobytes()).hexdigest(),
            flux=array(lc.flux),
            time=hashlib.sha256(lc.time.value.tobytes()).hexdigest(),
        ),
    )


def call(folder, tier, case, data, role, turn, lib):
    with (
        warnings.catch_warnings(record=True) as seen,
        lib.capture_dispatch() if lib is not None and turn < 0 else nullcontext() as calls,
    ):
        warnings.simplefilter("always")
        cpu = time.process_time_ns()
        start = time.perf_counter_ns()
        with lib.accelerate_lomb_scargle() if role == "rastropy" else nullcontext():
            result = compute(folder, tier, case, data)
        end = time.perf_counter_ns()
        used = time.process_time_ns() - cpu
    assert methods() == OLD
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
        from rastropy import _lomb_scargle

        assert lib._lomb_scargle is _lomb_scargle and expected is not None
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
                    record = call(folder, tier, case, data, role, turn, lib)
                    emit(case=key, **record)
                    assert source(data) == before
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
                        required = {"grid": 3 * CASES[case]}
                        if CASES[case] > 1:
                            required["fastchi2"] = 1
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
