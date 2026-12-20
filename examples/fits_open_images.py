"""Use one open file per exposure or get a fresh array for each extension."""

import argparse
from pathlib import Path

import numpy as np
from astropy.io import fits


def planes(paths, extensions=(1,), *, separate=False, headers=False, copy=False):
    """Return images in file and extension order, optionally with their headers."""
    extensions = tuple(extensions)
    options = {"memmap": False} if copy else {}
    results = []
    for path in paths:
        if separate:
            for i in extensions:
                if headers:
                    value = fits.getdata(path, ext=i, header=True, **options)
                else:
                    value = fits.getdata(path, ext=i, **options)
                results.append(value)
        else:
            with fits.open(path, **options) as hdus:
                for i in extensions:
                    hdu = hdus[i]
                    results.append((hdu.data, hdu.header) if headers else hdu.data)
    return results


def flag_counts(paths, *, separate=False):
    """Count pixels with flag 256 in each Hubble quality image."""
    arrays = planes(paths, (3,), separate=separate)
    return [int(np.count_nonzero(a & 256)) for a in arrays]


def crop_cube(paths, output, *, separate=False):
    """Write the same detector window from every TESS science image."""
    frames = planes(paths, separate=separate)
    windows = [a[1007:1071, 1036:1100] for a in frames]
    if any(w.shape != (64, 64) for w in windows):
        raise ValueError("Expected a 64 by 64 window in every exposure")
    fits.PrimaryHDU(np.stack(windows)).writeto(output)


def sum_frames(paths, output, *, separate=False):
    """Accumulate the M13 primary images in order in binary64."""
    frames = planes(paths, (0,), separate=separate)
    total = np.zeros(frames[0].shape, dtype=np.float64)
    for frame in frames:
        if frame.shape != total.shape:
            raise ValueError("Image shapes differ")
        total += frame
    fits.PrimaryHDU(total).writeto(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=["shapes", "flags", "crop", "sum"])
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--ext", type=int, action="append", help="repeat to read multiple images")
    parser.add_argument("--getdata", action="store_true", help="use fits.getdata for each image")
    parser.add_argument("--output", type=Path, help="new FITS file for crop or sum")
    args = parser.parse_args()
    if (args.operation in ("crop", "sum")) != (args.output is not None):
        parser.error("Supply --output exactly for crop or sum")
    if args.operation != "shapes" and args.ext is not None:
        parser.error("Use --ext only with shapes")
    if args.operation == "shapes":
        indices = tuple(args.ext or [1])
        images = planes(args.paths, indices, separate=args.getdata)
        keys = ((p, i) for p in args.paths for i in indices)
        for (path, index), data in zip(keys, images, strict=True):
            print(path, index, data.shape, data.dtype.str)
    elif args.operation == "flags":
        counts = flag_counts(args.paths, separate=args.getdata)
        for path, n in zip(args.paths, counts, strict=True):
            print(path, n)
    elif args.operation == "crop":
        crop_cube(args.paths, args.output, separate=args.getdata)
    else:
        sum_frames(args.paths, args.output, separate=args.getdata)


if __name__ == "__main__":
    main()
