"""Decode the CCD storage and independently build a complete 16-bit palette."""

import hashlib
import json
import math
import sys
import warnings
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.visualization import simple_norm
from matplotlib import _cm_listed, colormaps

import rastropy as rt
from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development296.study import FRAMES
from docs.benchmarks.development354.study import HERE

sys.path.insert(0, str(HERE.parent / "development296"))
from docs.benchmarks.development296.independent import load, preview  # noqa: E402


def scalar(index, low, span):
    if index <= low:
        return 0.0
    if index >= low + span:
        return 1.0
    return math.sqrt((index - low) / span)


def expected(raw):
    cuts, _ = preview(raw, False)
    low, high = cuts
    lut = np.array([scalar(i, low, high - low) for i in range(65536)], dtype="f8")
    palette = [
        (*[int(component * 255) for component in rgb], 255) for rgb in _cm_listed._viridis_data
    ]
    require(len(palette) == 256, "viridis")
    # Only the fixed 256 RGB triples are shared with the plotting package.
    encoded = np.array([palette[min(255, math.floor(256 * t))] for t in lut], "u1")
    return cuts, lut[raw], encoded[raw]


def compare(path, raw, cuts, scaled, pixels):
    image = fits.getdata(path, ext=0, memmap=False)
    require(image.dtype == np.uint16 and np.array_equal(raw, image), "decoded array")
    norm = simple_norm(image, "sqrt", percent=99, clip=True)
    intensity = norm(image)
    require([norm.vmin, norm.vmax] == cuts, "limits")
    require(intensity.dtype == np.float64 and not np.ma.is_masked(intensity), "normalization")
    require(np.array_equal(intensity.data.view("u8"), scaled.view("u8")), "all intensities")
    colors = colormaps["viridis"](intensity, bytes=True)
    require(colors.dtype == np.uint8 and np.array_equal(colors, pixels), "all colors")


def main(folder):
    template = sha(Path(_cm_listed.__file__))
    require(
        template == "ddad3698f5129ceb1792a445371286c08bc9080298e657b3054aea19c9659ef9", "palette"
    )
    result = {}
    with warnings.catch_warnings(), rt.capture_dispatch() as counts:
        warnings.simplefilter("error")
        for name in FRAMES:
            path = folder / name
            raw = load(path, name)
            cuts, scaled, colors = expected(raw)
            compare(path, raw, cuts, scaled, colors)
            with (
                rt.accelerate_fits(),
                rt.accelerate_image_limits(),
                rt.accelerate_image_rendering(),
            ):
                compare(path, raw, cuts, scaled, colors)
            result[name] = dict(
                limits=cuts,
                normalized=hashlib.sha256(scaled).hexdigest(),
                rgba=hashlib.sha256(colors).hexdigest(),
            )
            del raw, scaled, colors
            print(name, file=sys.stderr, flush=True)
    print(
        json.dumps(
            dict(
                palette=template, images=result, calls={":".join(k): v for k, v in counts.items()}
            ),
            allow_nan=False,
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
