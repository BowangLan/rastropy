"""Attach distances and lookback times to SDSS spectra with positive redshifts.

The numeric cuts include targets of different classes. The model is an
example. Choose parameters and quality cuts appropriate to the science.
"""

import argparse
from pathlib import Path
from typing import NamedTuple

import numpy as np
from astropy import units as u
from astropy.cosmology import LambdaCDM
from astropy.io import fits

FIELDS = ("Z", "Z_VI", "Z_PIPE")
IDS = ("PLATE", "MJD", "FIBERID")


class Sample(NamedTuple):
    rows: np.ndarray
    plate: np.ndarray
    mjd: np.ndarray
    fiber: np.ndarray
    z: np.ndarray


def select(data, field, *, paired=False, limit=None):
    """Retain file order. Paired DR12 runs use identical rows for Z_VI and Z_PIPE."""
    if field not in FIELDS or (paired and field == "Z"):
        raise ValueError("use a catalog redshift field, Z_VI or Z_PIPE for paired inputs")
    if limit is not None and (type(limit) is not int or limit <= 0):
        raise ValueError("the row limit must be a positive integer")
    required = ("Z_VI", "Z_PIPE") if paired else (field,)
    for key in (*required, *IDS):
        if key not in data.names:
            raise ValueError(f"missing column {key}")
        col = data.columns[key]
        formats = ("E", "D") if key in required else ("I", "J")
        if (
            col.format not in formats
            or col.dim
            or col.bzero is not None
            or col.bscale is not None
            or col.null is not None
            or col.unit not in (None, "", "-")
        ):
            raise ValueError(f"expected an unscaled SDSS column {key}")
    z = data[field].astype(np.float64)

    def valid(x):
        return np.isfinite(x) & (x > 0) & (x <= 6)

    mask = valid(z)
    if paired:
        other = "Z_VI" if field == "Z_PIPE" else "Z_PIPE"
        mask &= valid(data[other])
    rows = np.flatnonzero(mask)[:limit]
    if not rows.size:
        raise ValueError("no rows have the required redshifts in (0, 6]")
    ids = [data[name][rows].astype(np.int32, copy=False) for name in IDS]
    return Sample(rows, *ids, z[rows])


def model():
    """An illustrative open model with a nonzero radiation term."""
    return LambdaCDM(H0=70.0, Om0=0.3, Ode0=0.65, Tcmb0=2.7255)


def call(method, z):
    return method(z)


def distances(cosmology, z, *, unique=False, invoke=call):
    """Optionally compute only on distinct redshifts and undo the sorting."""
    if unique:
        z, restore = np.unique(z, return_inverse=True)
    elapsed = invoke(cosmology.lookback_time, z)
    distance = invoke(cosmology.comoving_distance, z)
    absorption = invoke(cosmology.absorption_distance, z)
    if unique:
        return elapsed[restore], distance[restore], absorption[restore]
    return elapsed, distance, absorption


def save(dest, source, field, paired, cosmology, sample, values):
    elapsed, dc, x = values
    fields = [
        fits.Column(name="ROW", format="K", array=sample.rows),
        *[
            fits.Column(name=key, format="J", array=v)
            for key, v in zip(IDS, sample[1:4], strict=True)
        ],
        fits.Column(name="Z", format="D", array=sample.z),
        fits.Column(name="LOOKBACK", format="D", unit="Gyr", array=elapsed.to_value(u.Gyr)),
        fits.Column(name="DC", format="D", unit="Mpc", array=dc.to_value(u.Mpc)),
        fits.Column(name="X", format="D", array=x),
    ]
    hdu = fits.BinTableHDU.from_columns(fields, name="DISTANCES")
    hdu.header.update(
        SOURCE=Path(source).name,
        ZFIELD=field,
        PAIRED=paired,
        ROWBASE=(0, "Zero-based ROW in the first table extension"),
        MODEL="LambdaCDM",
        H0=(cosmology.H0.to_value(u.km / u.s / u.Mpc), "km/s/Mpc"),
        OM0=cosmology.Om0,
        ODE0=cosmology.Ode0,
        TCMB0=(cosmology.Tcmb0.to_value(u.K), "K"),
        NEFF=cosmology.Neff,
        MNU=(0.0, "eV per species"),
    )
    hdu.writeto(dest)


def attach(path, dest, field="Z", *, paired=False, limit=None, unique=False, compute=distances):
    """Read one catalog and create a new FITS file. Return the number of rows."""
    sample = select(fits.getdata(path, 1, memmap=True), field, paired=paired, limit=limit)
    cosmology = model()
    values = compute(cosmology, sample.z, unique=unique)
    save(dest, path, field, paired, cosmology, sample, values)
    return len(sample.z)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("-o", "--output", type=Path, required=True)
    parser.add_argument("--field", choices=FIELDS, default="Z")
    parser.add_argument("--paired", action="store_true", help="require both Z_VI and Z_PIPE")
    parser.add_argument("--limit", type=int, help="take the first N selected rows")
    parser.add_argument("--unique", action="store_true", help="integrate distinct values once")
    a = parser.parse_args()
    n = attach(a.catalog, a.output, a.field, paired=a.paired, limit=a.limit, unique=a.unique)
    print(f"Saved {n:,} spectra with distances and lookback times using {a.field}")


if __name__ == "__main__":
    main()
