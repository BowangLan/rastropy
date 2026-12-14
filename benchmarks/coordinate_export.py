"""End-to-end catalog target list production with frozen inputs and paired controls."""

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
import pyarrow
import pyarrow.parquet as pq
from astropy import units as u
from astropy.coordinates import Angle, SkyCoord, SphericalRepresentation
from astropy.io import fits

import rastropy
from rastropy import _native, coordinates
from rastropy.coordinates import _format

STUDY = Path(__file__).resolve().parents[1] / "docs/benchmarks/development233"
SDSS = "199776ca1f3778deb87d0c7d3ac65ce816ce9dc5836c31d9becbfe81b4f46a84"
ZTF = "d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30"
SAVED = SkyCoord.to_string, Angle.to_string
POINT = SkyCoord(17.0, -28.0, unit="deg")
ORDER = ("012", "120", "201", "210", "102", "021")


def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def identity():
    return dict(
        python=platform.python_version(),
        numpy=np.__version__,
        astropy=astropy.__version__,
        pyarrow=pyarrow.__version__,
        rastropy=rastropy.__version__,
        native=sha(_native.__file__),
        adapter=sha(_format.__file__),
        facade=sha(rastropy.__file__),
        coordinates=sha(coordinates.__file__),
        driver=sha(__file__),
        oracle=sha(STUDY / "expected.json"),
        seed=os.getenv("PYTHONHASHSEED"),
        cpu=sorted(os.sched_getaffinity(0)),
        threads={
            n: os.getenv(n + "_NUM_THREADS") for n in ("OMP", "MKL", "OPENBLAS", "NUMEXPR", "RAYON")
        },
        errors=np.geterr(),
    )


def load(path, tier, field, cls=SkyCoord):
    if tier == "large":
        with fits.open(path, memmap=True) as f:
            data = f[1].data
            selected = (data["Z_VI"] > 3.0) & (data["CLASS_PERSON"] == 3) if field else slice(None)
            return cls(data["RA"][selected], data["DEC"][selected], unit="deg")
    quality = field and tier == "super"
    cols = ["objra", "objdec"]
    if field:
        cols.append("lightcurve.catflags" if quality else "nepochs")
    with pq.ParquetFile(path) as f:
        groups = [0] if tier == "medium" else list(range(f.num_row_groups))
        data = f.read_row_groups(groups, columns=cols, use_threads=False)
    ra, dec = [data[k].to_numpy() for k in cols[:2]]
    c = cls(ra, dec, unit="deg")
    if field:
        inside = c.separation(POINT) < 1 * u.deg
        if quality:
            flags = data["lightcurve"].combine_chunks().field("catflags")
            count = np.add.reduceat(
                flags.values.to_numpy() == 0, flags.offsets.to_numpy()[:-1], dtype=np.int64
            )
        else:
            count = data["nepochs"].to_numpy()
        c = c[inside & (count >= 10)]
    return c


def export(path, tier, mode, dst, role):
    with rastropy.accelerate_coordinate_formatting() if role == "rastropy" else nullcontext():
        c = load(path, tier, mode == "field", coordinates.SkyCoord if role == "local" else SkyCoord)
        if role == "columns":
            sph = c.frame.represent_as(SphericalRepresentation)
            ra = sph.lon.to_string(unit=u.hour, pad=True, precision=2, sep=":")
            dec = sph.lat.to_string(unit=u.deg, alwayssign=True, pad=True, precision=2, sep=":")
            labels = [f"{x} {y}" for x, y in zip(ra, dec, strict=True)]
        else:
            labels = c.to_string("hmsdms", precision=2, sep=":")
        with dst.open("wb") as stream:
            stream.write(("\n".join(labels) + "\n").encode("ascii"))
    return c, labels


def observe(c, labels, dst, seen):
    assert (SkyCoord.to_string, Angle.to_string) == SAVED
    assert type(labels) is list and all(type(s) is str and len(s) == 24 for s in labels)
    assert c.shape == (len(labels),)
    assert type(c) in (SkyCoord, coordinates.SkyCoord)
    assert any(type(v) is SphericalRepresentation for v in c.frame.cache["representation"].values())
    return dict(
        n=len(labels),
        first=labels[0],
        last=labels[-1],
        columns=[
            [x.dtype.str, hashlib.sha256(np.asarray(x).tobytes()).hexdigest()]
            for x in (c.data.lon, c.data.lat)
        ],
        size=dst.stat().st_size,
        sha256=sha(dst),
        warnings=[
            [w.category.__name__, str(w.message), Path(w.filename).name, w.lineno] for w in seen
        ],
    )


def schedule(mode):
    if mode == "field":
        roles = ("astropy", "control", "rastropy")
        return [(-1, k) for k in roles] + [
            (i, roles[int(j)]) for i, p in enumerate(ORDER) for j in p
        ]
    # The complete file gets a separate real-data warmup on a small prefix.
    roles = ("astropy", "rastropy")
    result = [(i, k) for i in range(4) for k in (roles if i % 2 == 0 else roles[::-1])]
    roles = ("columns", "rastropy")
    result += [(i, k) for i in range(4, 8) for k in (roles if i % 2 == 0 else roles[::-1])]
    return result


def run(sdss, ztf, tier, mode, log):
    if not __debug__:
        raise RuntimeError("Enable assertions")
    path = sdss if tier == "large" else ztf
    digest = SDSS if tier == "large" else ZTF
    assert sha(path) == digest
    env = identity()
    assert len(env["cpu"]) == 1 and set(env["threads"].values()) == {"1"} and env["seed"] == "0"
    expected = json.loads((STUDY / "expected.json").read_text())[tier + "_" + mode]
    with log.open("x") as f, tempfile.TemporaryDirectory(dir=log.parent) as tmp:
        target = Path(tmp) / "targets.txt"
        target.touch()

        def emit(**d):
            print(json.dumps(d), file=f, flush=True)

        emit(tier=tier, mode=mode, input=digest, identity=env)
        if mode == "all":
            c = load(path, tier, False)[:1024]
            with warnings.catch_warnings():
                warnings.simplefilter("default")
                old = c.to_string("hmsdms", sep=":", precision=2)
                with (
                    rastropy.accelerate_coordinate_formatting(),
                    rastropy.capture_dispatch() as calls,
                ):
                    assert old == c.to_string("hmsdms", sep=":", precision=2)
                    assert calls == {("coordinates.SkyCoord.to_string", "rust", "hmsdms"): 1}
                emit(
                    warmup=len(old),
                    sha256=hashlib.sha256(("\n".join(old) + "\n").encode()).hexdigest(),
                )
            del c, old
        for turn, role in schedule(mode):
            gc.collect()
            with (
                warnings.catch_warnings(record=True) as seen,
                rastropy.capture_dispatch() if turn < 0 else nullcontext() as calls,
            ):
                warnings.simplefilter("default")
                cpu = time.process_time_ns()
                start = time.perf_counter_ns()
                c, labels = export(path, tier, mode, target, role)
                end = time.perf_counter_ns()
                elapsed = time.process_time_ns() - cpu
            state = observe(c, labels, target, seen)
            if role == "columns":
                # Two separate arrays have their own final floating status.
                assert state == dict(expected, warnings=state["warnings"])
            else:
                assert state == expected, (state, expected)
            if calls is not None:
                assert calls == (
                    {("coordinates.SkyCoord.to_string", "rust", "hmsdms"): 1}
                    if role == "rastropy"
                    else {}
                )
            emit(
                role=role,
                turn=turn,
                start=start,
                end=end,
                cpu_ns=elapsed,
                peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                dispatch=None if calls is None else [[*k, v] for k, v in calls.items()],
                state=state,
            )
            del c, labels
        assert sha(path) == digest and identity() == env
        emit(complete=env)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("sdss", type=Path)
    p.add_argument("ztf", type=Path)
    p.add_argument("tier", choices=("medium", "large", "super"))
    p.add_argument("mode", choices=("all", "field"))
    p.add_argument("log", type=Path)
    run(**vars(p.parse_args()))
