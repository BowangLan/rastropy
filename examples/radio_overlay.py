"""Draw the FK5 grid over a Galactic channel of the Learn Astropy H I cube."""

import argparse
from pathlib import Path

from astropy import units as u
from astropy.io import fits
from astropy.wcs import WCS
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import PowerNorm
from matplotlib.figure import Figure


def draw(cube, output, channel):
    with fits.open(cube) as hdus:
        image = hdus[0].data[channel]
        wcs = WCS(hdus[0].header).celestial
        fig = Figure(figsize=(7.2, 5.4), dpi=120)
        FigureCanvasAgg(fig)
        ax = fig.add_subplot(projection=wcs)
        view = ax.imshow(image, origin="lower", cmap="magma", norm=PowerNorm(gamma=0.5))
        ax.set_xlabel("Galactic longitude")
        ax.set_ylabel("Galactic latitude")
        grid = ax.get_coords_overlay("fk5")
        grid.grid(color="white", alpha=0.65, linestyle="dotted")
        grid[0].set_ticks(spacing=60 * u.deg)
        grid[0].set_ticklabel(exclude_overlapping=True)
        grid[0].set_axislabel("Right ascension (J2000)")
        grid[1].set_axislabel("Declination (J2000)")
        fig.colorbar(view, ax=ax, label=hdus[0].header.get("BUNIT", ""), pad=0.18)
        fig.subplots_adjust(left=0.12, right=0.93, bottom=0.12, top=0.87)
        with output.open("xb") as stream:
            fig.savefig(stream, format="png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cube", type=Path)
    parser.add_argument("output", type=Path, help="New PNG path")
    parser.add_argument("--channel", type=int, default=300)
    args = parser.parse_args()
    draw(args.cube, args.output, args.channel)
