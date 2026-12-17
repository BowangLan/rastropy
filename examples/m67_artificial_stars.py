"""Add artificial stars to the Photutils M67 plate and measure differential aperture sums."""

import argparse
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.modeling.models import Gaussian2D
from astropy.table import Table
from photutils.aperture import AperturePhotometry, CircularAperture
from photutils.datasets import make_model_image


def catalog(count):
    """Use nested selections of a fixed 8 by 8 grid with subpixel jitter."""
    if count < 1 or count > 64:
        raise ValueError("Choose between 1 and 64 stars")
    rng = np.random.default_rng(3012026)
    row, col = np.divmod(rng.permutation(64), 8)
    return Table(
        {
            "x_mean": 64 + 132 * col + rng.uniform(-20, 20, 64),
            "y_mean": 64 + 132 * row + rng.uniform(-20, 20, 64),
            "amplitude": rng.uniform(100, 900, 64),
            "x_stddev": rng.uniform(0.85, 1.2, 64),
            "y_stddev": rng.uniform(0.75, 1.05, 64),
            "theta": rng.uniform(-np.pi, np.pi, 64),
        }
    )[:count]


def measure(path, count=4, method="integrate"):
    """Measure the aperture increment at known positions in uncalibrated plate units."""
    with fits.open(path, memmap=False) as hdus:
        image = hdus[0].data.astype(np.float64)
    if image.shape != (1059, 1059):
        raise ValueError("Expected the 1059 by 1059 M67 field")
    sources = catalog(count)
    stars = make_model_image(
        image.shape,
        Gaussian2D(),
        sources,
        model_shape=(9, 9),
        x_name="x_mean",
        y_name="y_mean",
        discretize_method=method,
        discretize_oversample=10,
    )
    injected = image + stars
    positions = np.column_stack((sources["x_mean"], sources["y_mean"]))
    aperture = CircularAperture(positions, r=3.0)
    before = AperturePhotometry(image, aperture, method="exact")
    after = AperturePhotometry(injected, aperture, method="exact")
    sources["before"] = before.flux
    sources["after"] = after.flux
    sources["increment"] = after.flux - before.flux
    sources["area"] = after.area
    sources["flags"] = before.flags | after.flags
    return sources, image, stars, injected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plate", type=Path, help="Photutils M6707HH.fits")
    parser.add_argument("--count", type=int, default=4)
    parser.add_argument(
        "--method", choices=("center", "oversample", "integrate"), default="integrate"
    )
    parser.add_argument("--output", type=Path, help="Write a new ECSV table")
    args = parser.parse_args()
    table, _, _, _ = measure(args.plate, args.count, args.method)
    if args.output:
        table.write(args.output, format="ascii.ecsv")
    print(table["x_mean", "y_mean", "increment"])


if __name__ == "__main__":
    main()
