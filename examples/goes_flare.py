"""Find the largest GOES-15 XRS-B measurement in the bundled FITS file."""

import argparse
import hashlib
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from sunpy import timeseries as ts

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/benchmarks/development222/inputs/go1520110607.fits"
DIGEST = "6841b305861e79ccbec8008795a58c8551e80b2d7a5af99a66ae1fbe25d89689"


def peak(reference=False):
    if hashlib.sha256(SOURCE.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("The bundled GOES-15 observation has changed.")
    if reference:
        scope = nullcontext()
    else:
        import rastropy

        scope = rastropy.accelerate_datetime64(format_strings=True)
    with scope:
        series = ts.TimeSeries(SOURCE)
        times = series.time
        flux = series.quantity("xrsb")
        i = int(np.nanargmax(flux.value))
        return times[i].utc.isot, float(flux.value[i]), flux.unit, len(times)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--astropy", action="store_true", help="Use unmodified Astropy")
    isot, value, unit, count = peak(parser.parse_args().astropy)
    print(f"{count:,} samples. Peak XRS-B flux {value:.6g} {unit} at {isot} UTC.")
