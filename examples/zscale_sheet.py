"""Compare FITS exposures with a shared ZScale range or one range per frame."""

import argparse
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.visualization import ZScaleInterval


def cube(paths, ext=0):
    """Build a contiguous cube in file order, preserving the pixel dtype."""
    paths = tuple(paths)
    if not paths:
        raise ValueError("Supply at least one exposure")
    for i, path in enumerate(paths):
        frame = fits.getdata(path, ext=ext, memmap=False)
        if type(frame) is not np.ndarray or frame.ndim != 2 or frame.dtype.kind not in "fiu":
            raise ValueError(f"Expected one numeric 2D image in {path}")
        if i == 0:
            result = np.empty((len(paths), *frame.shape), dtype=frame.dtype)
        if frame.shape != result.shape[1:] or frame.dtype != result.dtype:
            raise ValueError("Frames must have the same dimensions and dtype")
        result[i] = frame
        del frame
    return result


def limits(array, contrast=0.25):
    """Use Astropy's default sample budget and the caller's contrast."""
    return ZScaleInterval(contrast=contrast).get_limits(array)


def tile(image, cuts, step):
    """Map a sparse preview to bytes, with FITS row zero at the bottom."""
    low, high = map(float, cuts)
    sample = image[::step, ::step].astype(np.float64)
    with np.errstate(invalid="ignore"):
        if high == low:
            sample.fill(0)
        else:
            sample -= low
            sample /= high - low
            np.clip(sample, 0, 1, out=sample)
            np.nan_to_num(sample, copy=False)
    return np.rint(255 * sample[::-1]).astype(np.uint8)


def sheet(paths, output, *, ext=0, contrast=0.25, step=8, per_frame=False, select=limits):
    """Save a grayscale PNG and return the exact limits used for each frame."""
    from PIL import Image

    if type(step) is not int or step < 1:
        raise ValueError("Sampling step must be a positive integer")
    images = cube(paths, ext)
    if per_frame:
        cuts = [select(frame, contrast) for frame in images]
    else:
        cuts = [select(images, contrast)] * len(images)
    cols = min(4, len(images))
    rows = (len(images) + cols - 1) // cols
    height, width = images[0, ::step, ::step].shape
    result = Image.new("L", (width * cols, height * rows))
    for i, (image, cut) in enumerate(zip(images, cuts, strict=True)):
        item = Image.fromarray(tile(image, cut, step))
        result.paste(item, (width * (i % cols), height * (i // cols)))
    with Path(output).open("xb") as f:
        result.save(f, format="PNG")
    return cuts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--ext", type=int, default=0)
    parser.add_argument("--contrast", type=float, default=0.25)
    parser.add_argument("--step", type=int, default=8)
    parser.add_argument(
        "--per-frame", action="store_true", help="compute a range for each exposure"
    )
    args = parser.parse_args()
    cuts = sheet(**vars(args))
    for path, (low, high) in zip(args.paths, cuts, strict=True):
        print(path, float(low), float(high))


if __name__ == "__main__":
    main()
