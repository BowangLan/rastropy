"""Reproject two images of the same field, using the ordinary Reproject API."""

import hashlib

import numpy as np
from astropy.wcs import WCS
from reproject import reproject_interp


def projection(kind, offset):
    wcs = WCS(naxis=2)
    wcs.wcs.ctype = [f"RA---{kind}", f"DEC--{kind}"]
    wcs.wcs.crval = [275.1958 + offset, -16.1717]
    wcs.wcs.crpix = [256.5, 256.5]
    wcs.wcs.cdelt = [-1 / 3600, 1 / 3600]
    return wcs


def main():
    detector = projection("SIN", 0.01)
    target = projection("TAN", 0)
    y, x = np.indices((512, 512), dtype=float)
    signal = np.exp(-((x - 210.5) ** 2 + (y - 300.2) ** 2) / 20)
    for exposure in (signal, 2 * signal):
        image, footprint = reproject_interp((exposure, detector), target, shape_out=signal.shape)
        print(int(footprint.sum()), hashlib.sha256(image.tobytes()).hexdigest())


if __name__ == "__main__":
    main()
