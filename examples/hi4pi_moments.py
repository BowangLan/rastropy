"""Make three spectral maps of the reduced HI4PI tutorial cube."""

import argparse
from pathlib import Path

import astropy.units as u
import numpy as np
from astropy.io import fits
from spectral_cube import SpectralCube


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cube", type=Path, help="FITS cube with a velocity axis")
    parser.add_argument("--how", choices=("auto", "cube", "slice", "ray"), default="auto")
    parser.add_argument("--output", type=Path, help="Write maps to a new directory")
    args = parser.parse_args()
    with fits.open(args.cube) as hdus:
        cube = SpectralCube.read(hdus)
    cube = cube.with_spectral_unit(u.km / u.s)
    maps = {
        "intensity": cube.moment0(how=args.how),
        "centroid": cube.moment1(how=args.how),
        "linewidth": cube.linewidth_sigma(how=args.how),
    }
    if args.output:
        args.output.mkdir(parents=True, exist_ok=False)
    for name, image in maps.items():
        count = np.count_nonzero(np.isfinite(image.value))
        print(f"{name} ({image.unit}) {count:,}/{image.size:,} finite pixels")
        if args.output:
            image.hdu.writeto(args.output / f"{name}.fits")


if __name__ == "__main__":
    main()
