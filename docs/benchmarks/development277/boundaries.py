"""Probe exact and neighboring photon-window endpoints on synthetic intervals."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from astropy.io import fits
from photons import digest, windows

from docs.benchmarks.development275.schedule import require


def sample(path):
    # Use the same clock header as LAT week 448. Place a single
    # exact-fit interval around the 2016 leap second among the others.
    centers = 504921604.0 + np.arange(-96, 97, dtype=float) * 900.0
    widths = np.resize([60.0, 59.0, 61.0, 120.0], centers.shape)
    start = centers - widths / 2
    stop = centers + widths / 2
    edges = np.concatenate([start + 30, stop - 30])
    # Repeat each exact edge to exercise both searchsorted side conventions.
    before, after = (np.nextafter(edges, x) for x in (-np.inf, np.inf))
    met = np.sort(np.concatenate([before, edges, edges, after]))
    event = fits.BinTableHDU.from_columns(
        [fits.Column(name="TIME", format="D", array=met)], name="EVENTS"
    )
    event.header.update(
        MJDREFI=51910.0, MJDREFF=0.00074287037037037, TIMESYS="TT", TIMEUNIT="s", TIMEZERO=0
    )
    gti = fits.BinTableHDU.from_columns(
        [
            fits.Column(name="START", format="D", array=start),
            fits.Column(name="STOP", format="D", array=stop),
        ],
        name="GTI",
    )
    fits.HDUList([fits.PrimaryHDU(), event, gti]).writeto(path)
    # A brute-force oracle in elapsed seconds. Integer and half-integer
    # translations by 30 seconds are exact for this sample and its neighbors.
    exact = ((met[:, None] - 30 >= start) & (met[:, None] + 30 <= stop)).any(axis=1)
    mask = np.zeros_like(exact)
    left = np.searchsorted(met, start + 30, side="left")
    right = np.searchsorted(met, stop - 30, side="right")
    for i, j in zip(left, right, strict=True):
        mask[i:j] = True
    require(np.array_equal(mask, exact), "oracle disagreement")
    return met, exact, np.isin(met, edges)


def explain(sample, index):
    """Compare the two floating-point paths to the first missed endpoints."""
    from astropy import units as u
    from astropy.time import Time

    times, start, stop, first, second, _ = sample
    t = times[index]
    j = int(np.searchsorted(start, t, side="right")) - 1
    origin = Time(51910.0, 0.00074287037037037, format="mjd", scale="tt").utc
    interval = origin + np.array([start[j], stop[j]]) * u.s
    grid = Time(first[index, ::2], second[index, ::2], format="jd", scale="utc")
    delta = (grid - interval).to_value(u.ps)
    require(grid[0] < interval[0] or grid[1] > interval[1], "first difference")
    return dict(
        met_seconds=float(t),
        endpoints_seconds=[float(t - 30), float(t + 30)],
        interval_seconds=[float(start[j]), float(stop[j])],
        utc_path_minus_direct_ps=delta.tolist(),
    )


def main():
    with TemporaryDirectory() as folder:
        file = Path(folder) / "windows.fits"
        times, ideal, boundary = sample(file)
        stock = windows(file, len(times))
        import rastropy

        with rastropy.capture_dispatch() as log, rastropy.accelerate_time_scales():
            current = windows(file, len(times))
    for ref, actual in zip(stock, current, strict=True):
        require(ref.shape == actual.shape and ref.dtype == actual.dtype, "array type")
        require(ref.strides == actual.strides and ref.flags.num == actual.flags.num, "storage")
        require(digest(ref) == digest(actual), "window product")
    require(log["time.utc_offset", "rust", "add"] == 4, "expected all four UTC operations")
    accepted = stock[-1]
    diff = ideal != accepted
    require(diff.any() and (ideal[diff] & boundary[diff]).all(), "unexpected edge behavior")
    print(
        json.dumps(
            {
                "events": len(times),
                "exact_edges": int(boundary.sum()),
                "ideal": int(ideal.sum()),
                "stock": int(accepted.sum()),
                "candidate": int(current[-1].sum()),
                "missed": int((ideal & ~accepted).sum()),
                "extra": int((~ideal & accepted).sum()),
                "differences_on_neighbors": int((diff & ~boundary).sum()),
                "first_difference": explain(stock, np.flatnonzero(diff)[0]),
                "digests": [digest(x) for x in stock],
                "calls": sorted([*k, n] for k, n in log.items()),
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
