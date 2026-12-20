"""Read local images, cut out a detector window or add a stack of aligned frames."""

import argparse
from pathlib import Path

import numpy as np
from astropy.io import fits


def images(paths, **options):
    """Keep the arrays alive after the convenience function closes the inputs."""
    return [fits.getdata(path, **options) for path in paths]


def science_chips(path):
    """Both science images of an HST ACS/WFC exposure."""
    return fits.getdata(path, ext=1), fits.getdata(path, ext=4)


def flag_counts(paths):
    """Count pixels with bit 256 set in the first quality plane of each file."""
    return [int(np.count_nonzero(fits.getdata(p, ext=3) & 256)) for p in paths]


def crop_cube(paths, output, *, x=1068, y=1039, half=32):
    """Save a fixed detector window from image extension 1 of successive frames."""
    if half < 1 or x < half or y < half:
        raise ValueError("Window must fit inside every image")
    windows = []
    for path in paths:
        frame = fits.getdata(path, ext=1)
        part = frame[y - half : y + half, x - half : x + half]
        if part.shape != (2 * half, 2 * half):
            raise ValueError("Window must fit inside every image")
        windows.append(part)
    fits.PrimaryHDU(np.stack(windows)).writeto(output)


def add_frames(paths, output):
    """Sum aligned images in file order using a float64 accumulator."""
    frames = images(paths)
    total = np.zeros(frames[0].shape, dtype=np.float64)
    for frame in frames:
        if frame.shape != total.shape:
            raise ValueError("Image shapes differ")
        total += frame
    fits.PrimaryHDU(total).writeto(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["shapes", "crop", "sum", "flags"])
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--output", type=Path, help="new FITS path for crop or sum")
    parser.add_argument("--ext", type=int, help="HDU number for shapes")
    args = parser.parse_args()
    if (args.operation in ("crop", "sum")) != (args.output is not None):
        parser.error("Use --output exactly with crop or sum")
    if args.operation != "shapes" and args.ext is not None:
        parser.error("Use --ext only with shapes")
    if args.operation == "sum":
        add_frames(args.paths, args.output)
    elif args.operation == "crop":
        crop_cube(args.paths, args.output)
    elif args.operation == "flags":
        for path, n in zip(args.paths, flag_counts(args.paths), strict=True):
            print(path, n)
    else:
        opts = {} if args.ext is None else {"ext": args.ext}
        for path, image in zip(args.paths, images(args.paths, **opts), strict=True):
            print(path, image.shape, image.dtype.str)
