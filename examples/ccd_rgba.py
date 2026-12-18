"""Prepare a stack of full-resolution RGBA planes for an interactive CCD viewer."""

from argparse import ArgumentParser
from pathlib import Path
from time import perf_counter_ns

from astropy.io import fits
from astropy.visualization import simple_norm
from matplotlib import colormaps


def render(paths):
    """Use independent 99% limits per frame and retain FITS row order."""
    cmap = colormaps["viridis"]
    frames = []
    normalize = color = 0
    for path in paths:
        image = fits.getdata(path, ext=0, memmap=False)
        norm = simple_norm(image, "sqrt", percent=99, clip=True)
        start = perf_counter_ns()
        intensity = norm(image)
        middle = perf_counter_ns()
        rgba = cmap(intensity, bytes=True)
        end = perf_counter_ns()
        normalize += middle - start
        color += end - middle
        frames.append(((norm.vmin, norm.vmax), rgba))
        del image, intensity
    return frames, normalize, color


if __name__ == "__main__":
    from PIL import Image

    parser = ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("images", type=Path, nargs="+")
    args = parser.parse_args()
    args.directory.mkdir()
    frames, _, _ = render(args.images)
    for i, (bounds, pixels) in enumerate(frames):
        name = args.directory / f"{i:03d}.png"
        Image.fromarray(pixels[::-1]).save(name)
        print(name, *bounds)
