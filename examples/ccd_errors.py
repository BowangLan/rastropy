"""A small, reproducible Astropy program for the uncertainties scope.

Pass a new output FITS filename. The counts and reference bias are simulated.
"""

import sys

import numpy as np
from astropy import units as u
from astropy.nddata import CCDData, StdDevUncertainty


def calibrate():
    rng = np.random.default_rng(51)
    shape = (256, 384)
    raw = rng.poisson(1120.0, size=shape).astype("f8")
    read_noise = 4.3  # adu
    bias_level = 100.0  # adu
    gain = 1.1 * u.electron / u.adu
    signal = np.maximum(raw - bias_level, 0)
    error = np.sqrt(signal / gain.value + read_noise**2)
    image = CCDData(raw, unit=u.adu, uncertainty=StdDevUncertainty(error), mask=raw > 1230)
    bias = CCDData(
        rng.normal(bias_level, read_noise / 4, shape),
        unit=u.adu,
        uncertainty=StdDevUncertainty(np.full(shape, read_noise / 4)),
    )
    flat = CCDData(
        rng.uniform(0.95, 1.05, shape),
        unit=u.one,
        uncertainty=StdDevUncertainty(np.full(shape, 0.003)),
    )
    corrected = image.subtract(bias).multiply(gain)
    return corrected.divide(flat)


if __name__ == "__main__":
    calibrate().write(sys.argv[1], format="fits")
