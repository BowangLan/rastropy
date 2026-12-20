"""Rebuild Gaia conversions from NumPy projections and direct ERFA, with stock state checks."""

import sys
import warnings
from pathlib import Path
from tempfile import TemporaryDirectory

import erfa
import numpy as np
from astropy import units as u
from astropy.io import fits

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.development363.stage import checksum
from docs.benchmarks.development365.outcomes import (
    PAIR,
    fields,
    observations,
    sha,
    stamps,
    state,
    warning,
)
from docs.benchmarks.development365.study import SIZES, TASKS
from examples.gaia_motion import catalog, chunks, inputs, julian_year, positions, validate


def polar(ra, dec):
    lon, lat, dist = erfa.ufunc.p2s(erfa.ufunc.s2c(ra, dec))
    lon[lon < 0] += 2 * np.pi
    return lon, lat, dist


def reference(args):
    a, b, p, q = (np.asarray(x) for x in args)
    ra, dec = a * (np.pi / 180), b * (np.pi / 180)
    s, c, m, n = np.sin(ra), np.cos(ra), np.sin(dec), np.cos(dec)
    vx = p * (-s) + q * (-m * c)
    vy = p * c + q * (-m * s)
    vz = p * 0.0 + q * n
    u0 = vx * (-s / n) + vy * (c / n) + vz * 0.0
    v0 = vx * (-m * c) + vy * (-m * s) + vz * n
    w0 = vx * (n * c) + vy * (n * s) + vz * m
    lon, lat, d = polar(ra, dec)
    t1, t2 = julian_year(2016.0).tdb, julian_year(2025.0).tdb
    # Match the pinned angular unit scale rather than rounding through seconds.
    scale = (u.mas / u.yr).to(u.rad / u.yr)
    x, y, mu, bv, _parallax, rv, status = erfa.ufunc.pmsafe(
        lon, lat, u0 * scale, v0 * scale, 0.0, 0.0, t1.jd1, t1.jd2, t2.jd1, t2.jd2
    )
    ra2, dec2, _ = polar(x, y)
    return (
        (lon, lat, d, u0, v0, w0),
        (x, y, mu * np.cos(y), bv, rv),
        (ra2 * (180 / np.pi), dec2 * (180 / np.pi)),
        status,
    )


def block(args):
    basis, stored, expected, status = reference(args)
    summary, message = warning(status)
    c = catalog(*args, julian_year(2016.0))
    before = state(c)
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        intermediate = c.data.represent_as(*PAIR)
        require(state(c) == before and not notes, "basis mutated frame or warned")
        moved = c.apply_space_motion(new_obstime=julian_year(2025.0))
    require(stamps(fields(intermediate)) == stamps(basis), "reference basis")
    require(stamps(fields(moved.data)) == stamps(stored), "reference propagation")
    record = observations(c, intermediate, moved, notes)
    require(str(notes[0].message) == message, "pmsafe report")
    require(stamps([moved.ra, moved.dec]) == stamps(expected), "reference exposed RA and Dec")
    return expected, summary, sha([before, record])


def recipe(path, tier, output):
    size = SIZES[tier]
    source = checksum(path)
    ra, dec = np.empty(size), np.empty(size)
    records, status, lengths = [], [], []
    with fits.open(path, memmap=True) as hdus:
        hdu = hdus["GAIA"]
        require(validate(hdu).jyear == 2016.0 and len(hdu.data) == size, "schema")
        ids = hdu.data["SOURCE_ID"].astype(np.int64)
        for part in chunks(size):
            args = inputs(hdu.data, part)
            expected, counts, obs = block(args)
            ra[part], dec[part] = expected
            status.append(counts)
            lengths.append(part.stop - part.start)
            records.append(obs)
    positions(output, ids, ra, dec, 2025.0)
    with fits.open(output, memmap=True) as hdus:
        hdu = hdus["POSITIONS"]
        require(
            hdu.header["REFEPOCH"] == 2025.0
            and hdu.header["TIMESYS"] == "TCB"
            and hdu.header["RADESYS"] == "ICRS"
            and hdu.columns.names == ["SOURCE_ID", "RA", "DEC"]
            and hdu.columns.units == ["", "deg", "deg"],
            "output schema",
        )
        for key, col in zip(hdu.columns.names, (ids, ra, dec), strict=True):
            require(np.array_equal(hdu.data[key].astype(col.dtype).view("u8"), col.view("u8")), key)
    require("rastropy" not in sys.modules, "reference imported candidate")
    return dict(
        rows=size,
        lengths=lengths,
        inputs={path.name: source},
        status=status,
        columns=stamps((ids, ra, dec)),
        state=sha(records),
        fits=checksum(output),
        bytes=output.stat().st_size,
    )


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        for k in sys.argv[2:] or TASKS:
            outcome = recipe(Path(sys.argv[1]) / f"{k}.fits", k, Path(tmp) / f"{k}.fits")
            print(canonical({k: outcome}).decode(), flush=True)
