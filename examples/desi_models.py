"""Evaluate flat, radiation-free models from a prefix of a DESI DR1 Cobaya chain."""

import argparse
from pathlib import Path

import numpy as np
from astropy import units as u
from astropy.cosmology import FlatLambdaCDM
from astropy.table import QTable


def project(path, rows, redshift, *, include_scales=False):
    if rows < 1 or not np.isfinite(redshift) or redshift < 0:
        raise ValueError("Expected a positive row count and finite nonnegative redshift")
    with path.open("rb") as stream:
        header = stream.readline().decode("ascii").strip()
        names = header.removeprefix("#").split()
        if not header.startswith("#") or len(names) != len(set(names)):
            raise ValueError("Expected a commented header with unique column names")
        columns = [names.index(k) for k in ("weight", "H0", "omegam")]
        data = np.loadtxt(stream, usecols=columns, max_rows=rows, ndmin=2)
    if not len(data) or not np.isfinite(data).all() or np.any(data[:, 0] <= 0):
        raise ValueError("Expected finite samples with positive weights")

    weight, hubble, matter = data.T
    critical = np.empty(len(weight))
    distance = np.empty(len(weight))
    if include_scales:
        little_h, hubble_distance, hubble_time = np.empty((3, len(weight)))
    for i, (h, m) in enumerate(zip(hubble, matter, strict=True)):
        model = FlatLambdaCDM(H0=h, Om0=m)
        critical[i] = model.critical_density0.to_value(u.g / u.cm**3)
        if include_scales:
            little_h[i] = model.h
            hubble_distance[i] = model.hubble_distance.to_value(u.Mpc)
            hubble_time[i] = model.hubble_time.to_value(u.Gyr)
        distance[i] = model.angular_diameter_distance(redshift).to_value(u.Mpc)
    table = QTable(
        {
            "weight": weight,
            "H0": hubble * (u.km / u.s / u.Mpc),
            "omegam": matter,
            "critical_density0": critical * u.g / u.cm**3,
            "matter_density0": (matter * critical) * u.g / u.cm**3,
            "angular_diameter_distance": distance * u.Mpc,
        },
        meta={"redshift": redshift, "model": "FlatLambdaCDM", "Tcmb0_K": 0.0},
    )
    if include_scales:
        table["h"] = little_h
        table["hubble_distance"] = hubble_distance * u.Mpc
        table["hubble_time"] = hubble_time * u.Gyr
    return table


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chain", type=Path)
    parser.add_argument("--rows", type=int, default=256, help="Maximum draws to read")
    parser.add_argument("--redshift", type=float, default=0.5)
    parser.add_argument(
        "--include-scales", action="store_true", help="Include h, Hubble distance and Hubble time"
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    table = project(args.chain, args.rows, args.redshift, include_scales=args.include_scales)
    table.write(args.output, format="ascii.ecsv")
    print(f"Saved {len(table)} models at redshift {args.redshift}")


if __name__ == "__main__":
    main()
