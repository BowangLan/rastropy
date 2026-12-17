"""Measure flux-weighted positions on consecutive TESS camera 4, CCD 3 images."""

import argparse
from pathlib import Path

import numpy as np
import photutils.centroids as centroids
from astropy.io import fits
from scipy.ndimage import maximum_filter


def image(path):
    with fits.open(path, memmap=False) as hdus:
        h = hdus[1]
        if (h.header["CAMERA"], h.header["CCD"], h.data.shape) != (4, 3, (2078, 2136)):
            raise ValueError("Expected a calibrated TESS camera 4 CCD 3 exposure")
        data = h.data[:2048, 44:2092].astype(np.float64)
        meta = (h.header["TSTART"], h.header["TSTOP"], h.header["DQUALITY"])
    if not np.isfinite(data).all():
        raise ValueError("Nonfinite science pixels require a separate mask policy")
    data -= np.median(data)
    return data, meta


def candidates(data, limit=None):
    """Return local maxima above five global MAD scales in detector row order."""
    if limit is not None and limit < 1:
        raise ValueError("limit must be positive")
    threshold = 5 * (1.4826 * np.median(np.abs(data)))
    y, x = np.nonzero((data > threshold) & (data == maximum_filter(data, size=5)))
    return x[:limit].astype(float), y[:limit].astype(float)


def track(paths, limit=None):
    """Keep the first exposure's search windows fixed throughout the series."""
    times, positions = [], []
    for path in paths:
        data, meta = image(path)
        if not times:
            x, y = candidates(data, limit)
        xc, yc = centroids.centroid_sources(data, x, y, box_size=7)
        times.append(meta)
        positions.append(np.column_stack((xc, yc)))
    if not times:
        raise ValueError("Provide at least one exposure")
    return np.asarray(times), np.column_stack((x, y)), np.stack(positions)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("files", type=Path, nargs="+")
    p.add_argument("--limit", type=int)
    p.add_argument("--output", type=Path, help="Write a new NPZ file")
    args = p.parse_args()
    times, peaks, xy = track(args.files, args.limit)
    total = len(times) * len(peaks)
    print(f"{len(times)} exposures, {len(peaks)} candidate peaks, {total} measurements")
    print("Median detector offset in pixels", np.median(xy[-1] - peaks, axis=0))
    if args.output:
        with args.output.open("xb") as out:
            np.savez(out, times=times, peaks=peaks, xy=xy)
