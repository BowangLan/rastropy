"""Count JWST flag bits, average bias frames or inspect a night of CCD exposures."""

import argparse
from pathlib import Path

import numpy as np
from astropy.io import fits


def quality_counts(paths):
    """Count DO_NOT_USE pixels in each JWST file with DQ at extension 3."""
    counts = []
    for path in paths:
        dq = fits.getdata(path, ext=3)
        counts.append(int(np.count_nonzero(dq & 1)))
    return counts


def mean_bias(paths, output):
    """Write the pixelwise mean of aligned biases with no clipping or overscan removal."""
    total = None
    for path in paths:
        image = fits.getdata(path)
        if total is None:
            total = np.zeros(image.shape, dtype=np.float64)
        elif image.shape != total.shape:
            raise ValueError("Bias shapes differ")
        total += image
    if total is None:
        raise ValueError("Need at least one bias")
    total /= len(paths)
    fits.PrimaryHDU(total).writeto(output)


def levels(paths):
    """Inspect the dynamic range and mean of each primary image in file order."""
    results = []
    for path in paths:
        image = fits.getdata(path)
        results.append((int(image.min()), int(image.max()), float(image.mean())))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["flags", "bias", "levels"])
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--output", type=Path, help="new FITS path for the mean bias")
    args = parser.parse_args()
    if (args.operation == "bias") != (args.output is not None):
        parser.error("Use --output only with bias, where it is required")
    if args.operation == "bias":
        mean_bias(args.paths, args.output)
    else:
        result = quality_counts if args.operation == "flags" else levels
        for path, value in zip(args.paths, result(args.paths), strict=True):
            print(path, value)
