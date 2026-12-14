"""Measure FITS image workflows on the published Hale LFC CCD frames."""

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
from contextlib import nullcontext
from pathlib import Path

import astropy
import numpy as np
from astropy import units as u
from astropy.io import fits
from astropy.io.fits.hdu import image
from astropy.io.fits.hdu.base import _ValidHDU
from astropy.nddata import CCDData, ccddata
from astropy.utils import iers

PINS = json.loads(
    (
        Path(__file__).resolve().parents[1] / "docs/benchmarks/development236/inputs.json"
    ).read_bytes()
)["lfc"]
TIERS = {
    "medium": (43,),
    "large": (1, 6, 14, 17, 37, 43),
    "super": (*range(1, 7), *range(14, 20), 37, 43),
}
CASES = ("headers", "pixels", "datasum", "pipeline")
ORDER = ("012", "120", "201", "210", "102", "021") * 2
ROLES = ("astropy", "control", "rastropy")
STAMP = "2016-01-16T00:00:00"


def methods():
    return (
        fits.Header.fromstring,
        fits.PrimaryHDU._scale_data,
        fits.ImageHDU._writedata_internal,
        fits.PrimaryHDU._calculate_datasum,
        _ValidHDU._compute_checksum,
    )


OLD = methods()


def clock(self):
    return STAMP


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def identity(folder, lib):
    assert methods() == OLD and _ValidHDU._get_timestamp is clock
    assert {k: sha(folder / k) for k in PINS} == PINS and not iers.conf.auto_download
    if lib is None:
        assert "rastropy" not in sys.modules
    return dict(
        input=PINS,
        python=platform.python_version(),
        astropy=astropy.__version__,
        numpy=np.__version__,
        driver=sha(__file__),
        image=sha(image.__file__),
        ccd=sha(ccddata.__file__),
        native=None if lib is None else sha(lib._native.__file__),
        adapter=None if lib is None else sha(lib._fits_image.__file__),
        cpu=sorted(os.sched_getaffinity(0)),
        seed=os.getenv("PYTHONHASHSEED"),
        threads={
            k: os.getenv(k + "_NUM_THREADS") for k in ("OMP", "MKL", "OPENBLAS", "RAYON", "NUMEXPR")
        },
        errors=np.geterr(),
    )


def paths(folder, tier):
    return [folder / f"ccd.{i:03}.0.fits" for i in TIERS[tier]]


def roundtrip(file):
    ccd = CCDData.read(file, unit=u.adu)
    ccd.header["ORIGFILE"] = file.name
    sink = io.BytesIO()
    ccd.write(sink, format="fits", checksum=True)
    blob = sink.getvalue()
    sink.seek(0)
    with fits.open(sink, checksum=True, memmap=False) as hdus:
        h = hdus[0]
        lazy = h._data_loaded
        pixels = h.data
        assert np.array_equal(pixels, ccd.data)
        assert h.verify_datasum() == 1 and h.verify_checksum() == 1
        return blob, pixels, lazy, h, str(ccd.unit)


def compute(files, case, work):
    if case == "headers":
        return [fits.getheader(f) for f in files]
    if case == "pixels":
        return [fits.getdata(f) for f in files]
    if case == "datasum":
        for hdu in work:
            hdu.add_datasum(when=STAMP)
        return work
    return [roundtrip(f) for f in files]


def array(a):
    assert type(a) is np.ndarray and a.dtype == np.dtype("uint16") and a.shape == (4128, 2080)
    return dict(
        shape=list(a.shape),
        dtype=a.dtype.str,
        strides=list(a.strides),
        flags=a.flags.num,
        base=type(a.base).__name__,
        sha256=digest(memoryview(a).cast("B")),
    )


def header(h):
    assert type(h) is fits.Header
    return dict(
        modified=h._modified,
        cards=len(h),
        sha256=digest(h.tostring().encode("ascii")),
        bscale=h.get("BSCALE"),
        bzero=h.get("BZERO"),
        name=h.get("OBJECT"),
    )


def observe_one(case, result):
    if case == "headers":
        return header(result)
    if case == "pixels":
        return array(result)
    if case == "datasum":
        assert result._data_loaded
        return dict(
            header=header(result.header),
            datasum=result.header["DATASUM"],
            pixels=array(result.data),
        )
    blob, pixels, loaded_before, h, unit = result
    return dict(
        file=digest(blob),
        size=len(blob),
        pixels=array(pixels),
        unit=unit,
        loaded_before=loaded_before,
        loaded_after=h._data_loaded,
        header=header(h.header),
        orig=h.header["ORIGFILE"],
        datasum=h.header["DATASUM"],
        checksum=h.header["CHECKSUM"],
        valid=[int(h._datasum_valid), int(h._checksum_valid)],
    )


def call(folder, tier, case, data, role, turn, lib):
    files = paths(folder, tier)
    work = [fits.PrimaryHDU(a) for a in data] if data is not None else None
    with (
        warnings.catch_warnings(record=True) as seen,
        lib.capture_dispatch() if lib is not None and turn < 0 else nullcontext() as calls,
    ):
        warnings.simplefilter("always")
        cpu = time.process_time_ns()
        start = time.perf_counter_ns()
        with lib.accelerate_fits() if role == "rastropy" else nullcontext():
            result = compute(files, case, work)
        end = time.perf_counter_ns()
        used = time.process_time_ns() - cpu
    assert methods() == OLD
    if work is not None:
        assert all(a is h.data for a, h in zip(data, work, strict=True))
    return dict(
        turn=turn,
        role=role,
        start=start,
        end=end,
        cpu_ns=used,
        peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        dispatch=None if calls is None else [[*k, n] for k, n in sorted(calls.items())],
        state=[observe_one(case, r) for r in result],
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
        from rastropy import _fits_image

        assert lib._fits_image is _fits_image and expected is not None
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
                data = [fits.getdata(f) for f in paths(folder, tier)] if case == "datasum" else None
                source = [array(a) for a in data] if data is not None else None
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
                        if role == "rastropy":
                            routed = {k for k, b, _, _ in record["dispatch"] if b == "rust"}
                            required = {
                                "headers": {"fits.header"},
                                "pixels": {"fits.scale"},
                                "datasum": {"fits.datasum"},
                                "pipeline": {
                                    "fits.header",
                                    "fits.write",
                                    "fits.scale",
                                    "fits.checksum",
                                    "fits.datasum",
                                },
                            }
                            assert required[case] <= routed
                if data is not None:
                    assert [array(a) for a in data] == source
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
    from unittest.mock import patch

    with patch.object(_ValidHDU, "_get_timestamp", clock):
        run(a.folder, a.output, a.mode, json.loads(a.expected.read_bytes()) if a.expected else None)
