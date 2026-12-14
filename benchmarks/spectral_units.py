"""Real DESI coadd and redshift conversion workflows for the pinned consumer profile."""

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
import numpy as np
import specutils
from astropy import units as u
from astropy.io import fits
from astropy.nddata import StdDevUncertainty
from specutils import Spectrum
from specutils.spectra import spectrum_mixin

COADD = "coadd-sv3-dark-26065.fits"
REDSHIFT = "redrock-sv3-dark-26065.fits"
INPUTS = {
    COADD: "d6897d9c0502df1863865dd559f7ec356eaf175f9a1b4f0b35b852def44b5013",
    REDSHIFT: "b1191b555b01ba13a79caa90035dd06e7f853a73b5834d349739f8781fb6df46",
}
TIERS = {"medium": 64, "large": 512, "super": 3466}
CASES = ("flux", "rest", "spectrum", "pipeline")
ORDER = ("012", "120", "201", "210", "102", "021")
ROLES = ("astropy", "control", "rastropy")
OLD = u.UnitBase.to, u.UnitBase.get_converter, u.Quantity.to, u.Quantity.to_value
BANDS = (("B", 0, 5780), ("R", 5780, 7570), ("Z", 7570, np.inf))


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def identity(folder, lib):
    assert (u.UnitBase.to, u.UnitBase.get_converter, u.Quantity.to, u.Quantity.to_value) == OLD
    assert all(sha(folder / k) == d for k, d in INPUTS.items())
    return dict(
        inputs=INPUTS,
        python=platform.python_version(),
        astropy=astropy.__version__,
        numpy=np.__version__,
        specutils=specutils.__version__,
        driver=sha(__file__),
        mixin=sha(spectrum_mixin.__file__),
        native=None if lib is None else sha(lib._native.__file__),
        adapter=None if lib is None else sha(lib._spectral.__file__),
        cpu=sorted(os.sched_getaffinity(0)),
        seed=os.getenv("PYTHONHASHSEED"),
        threads={
            k: os.getenv(k + "_NUM_THREADS") for k in ("OMP", "MKL", "OPENBLAS", "RAYON", "NUMEXPR")
        },
        errors=np.geterr(),
    )


def load(folder, tier, case):
    n = TIERS[tier]
    with (
        fits.open(folder / COADD, memmap=False) as c,
        fits.open(folder / REDSHIFT, memmap=True) as red,
    ):
        table = red["REDSHIFTS"].data
        ids = c["FIBERMAP"].data["TARGETID"]
        assert np.array_equal(ids, table["TARGETID"])
        z = table["Z"]
        rows = slice(0, n)
        if case in ("rest", "pipeline"):
            rows = np.flatnonzero((table["ZWARN"] == 0) & (z > 0))[:n]
        parts = []
        for arm, lo, hi in BANDS:
            wave = c[arm + "_WAVELENGTH"].data
            where = np.flatnonzero((wave >= lo) & (wave < hi))
            sl = slice(where[0], where[-1] + 1)
            assert np.array_equal(wave[sl], wave[where])
            flux = c[arm + "_FLUX"]
            unit = u.Unit(flux.header["BUNIT"], format="fits")
            assert unit == u.Unit(1.0e-17 * u.erg / u.s / u.cm**2 / u.AA)
            parts.append(
                (
                    wave[sl],
                    flux.data[rows, sl],
                    c[arm + "_IVAR"].data[rows, sl],
                    c[arm + "_MASK"].data[rows, sl],
                )
            )
        wave, data, ivar, mask = [np.concatenate(xs, axis=-1) for xs in zip(*parts, strict=True)]
        target = np.array(ids[rows], dtype=np.int64)
        z = np.array(z[rows], dtype=np.float64)
    assert np.all(np.diff(wave) > 0) and np.all(np.isfinite(data))
    valid = (ivar > 0) & np.isfinite(ivar)
    sigma = np.full_like(ivar, np.inf)
    np.divide(1.0, np.sqrt(ivar, where=valid, out=np.zeros_like(ivar)), out=sigma, where=valid)
    bad = (mask != 0) | ~valid
    wavelength = wave << u.AA
    flux = data << unit
    if case == "flux":
        return flux, wavelength
    if case == "rest":
        return (wave / (1.0 + z[:, None])) << u.AA
    return Spectrum(
        flux=flux,
        spectral_axis=wavelength,
        spectral_axis_index=1,
        uncertainty=StdDevUncertainty(sigma, unit=unit),
        mask=bad,
        meta=dict(targetid=target, redshift=z),
    )


def compute(folder, tier, case, data):
    if case == "flux":
        flux, wave = data
        return flux.to(u.Jy, equivalencies=u.spectral_density(wave))
    if case == "rest":
        return data.to_value(u.Hz, equivalencies=u.spectral())
    if case == "pipeline":
        data = load(folder, tier, case)
    return data.with_flux_unit(u.Jy)


def array(x):
    values = np.asarray(x)
    assert values.flags.c_contiguous and not values.dtype.hasobject
    return dict(
        shape=list(values.shape),
        dtype=values.dtype.str,
        strides=list(values.strides),
        unit=str(getattr(x, "unit", None)),
        cls=type(x).__name__,
        flags=x.flags.num,
        sha256=hashlib.sha256(memoryview(values).cast("B")).hexdigest(),
    )


def observe(data):
    if data is None:
        return None
    if type(data) is tuple:
        return list(map(array, data))
    if type(data) is Spectrum:
        assert type(data.uncertainty) is StdDevUncertainty
        return dict(
            cls=type(data).__name__,
            flux=array(data.flux),
            axis=array(data.spectral_axis),
            mask=array(data.mask),
            uncertainty=array(data.uncertainty.quantity),
            metadata={k: array(x) for k, x in data.meta.items()},
            n_mask=int(data.mask.sum()),
            spectral_axis_index=int(data.spectral_axis_index),
        )
    return array(data)


def call(folder, tier, case, data, role, turn, lib):
    with (
        warnings.catch_warnings(record=True) as seen,
        lib.capture_dispatch() if lib is not None and turn < 0 else nullcontext() as calls,
    ):
        warnings.simplefilter("always")
        cpu = time.process_time_ns()
        start = time.perf_counter_ns()
        with lib.accelerate_spectral() if role == "rastropy" else nullcontext():
            result = compute(folder, tier, case, data)
        end = time.perf_counter_ns()
        used = time.process_time_ns() - cpu
    assert (u.UnitBase.to, u.UnitBase.get_converter, u.Quantity.to, u.Quantity.to_value) == OLD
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
        from rastropy import _spectral

        assert lib._spectral is _spectral and expected is not None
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
                        assert bool(record["dispatch"]) == (
                            role == "rastropy" and key != "medium_rest"
                        ), (key, role, record["dispatch"])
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
