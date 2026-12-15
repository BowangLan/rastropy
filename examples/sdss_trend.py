"""Estimate a weighted cubic trend in an SDSS COADD spectrum using Astropy."""

import argparse
from pathlib import Path

import numpy as np
from astropy.io import fits
from astropy.modeling import fitting, models


def residuals(path):
    spectrum = fits.getdata(path, "COADD")
    flux, wave, ivar = (np.asarray(spectrum[k], float) for k in ("flux", "loglam", "ivar"))
    keep = np.isfinite(wave) & np.isfinite(flux) & np.isfinite(ivar) & (ivar > 0)
    if keep.sum() < 4 or np.ptp(wave[keep]) == 0:
        raise ValueError("Need four usable samples spanning a wavelength interval")
    x = wave[keep]
    x = 2.0 * (x - x.min()) / np.ptp(x) - 1.0
    # Least squares weights multiply residuals, so use inverse standard deviation.
    fitter = fitting.TRFLSQFitter()
    trend = fitter(models.Chebyshev1D(3), x, flux[keep], weights=np.sqrt(ivar[keep]))
    residual = np.full(flux.shape, np.nan)
    residual[keep] = flux[keep] - trend(x)
    return trend.parameters, residual


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spectrum", type=Path)
    parser.add_argument("--output", type=Path, help="write residuals to a new .npy file")
    args = parser.parse_args()
    parameters, residual = residuals(args.spectrum)
    print("Chebyshev coefficients", parameters.tolist())
    print("Usable samples", np.isfinite(residual).sum())
    if args.output:
        with args.output.open("xb") as output:
            np.save(output, residual, allow_pickle=False)
