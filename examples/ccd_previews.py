"""Build a contact sheet using full-resolution percentile limits for each CCD."""

import argparse
from pathlib import Path
from time import perf_counter_ns

import numpy as np
from astropy.io import fits
from astropy.visualization import simple_norm
from PIL import Image


def previews(paths, output, *, overscan=0, step=8):
    """Sample every step-th pixel. Arrange thumbnails left to right, then down."""
    if not paths or step < 1 or overscan < 0:
        raise ValueError("provide images, positive stride and nonnegative overscan width")
    cuts = []
    elapsed = 0
    cols = min(len(paths), 4)
    rows = (len(paths) + cols - 1) // cols
    for i, path in enumerate(paths):
        image = fits.getdata(path, ext=0, memmap=False)
        if image.ndim != 2 or image.shape[1] <= overscan:
            raise ValueError(f"unexpected image dimensions in {path}")
        if overscan:
            bias = np.median(image[:, -overscan:], axis=1, keepdims=True)
            image = np.subtract(image[:, :-overscan], bias, dtype=np.float32)
        start = perf_counter_ns()
        norm = simple_norm(image, "sqrt", percent=99.0, clip=True)
        elapsed += perf_counter_ns() - start
        cuts.append((norm.vmin, norm.vmax))
        scaled = norm(image[::step, ::step])
        pixels = np.rint(scaled.data[::-1] * 255).astype("u1")
        if i == 0:
            height, width = pixels.shape
            sheet = Image.new("L", (width * cols, height * rows))
        if pixels.shape != (height, width):
            raise ValueError("all thumbnails must have the same dimensions")
        sheet.paste(Image.fromarray(pixels), (i % cols * width, i // cols * height))
    with Path(output).open("xb") as stream:
        sheet.save(stream, format="PNG")
    return cuts, elapsed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("images", type=Path, nargs="+")
    parser.add_argument("--overscan", type=int, default=0, help="rightmost columns for row bias")
    parser.add_argument("--step", type=int, default=8)
    args = parser.parse_args()
    limits, _ = previews(args.images, args.output, overscan=args.overscan, step=args.step)
    for path, (lo, hi) in zip(args.images, limits, strict=True):
        print(path, lo, hi)
