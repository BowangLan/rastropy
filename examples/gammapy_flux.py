"""Fit the same simulated spectrum twice and verify the model and covariance."""

from contextlib import nullcontext

import numpy as np
from astropy import units as u
from astropy.table import Table
from gammapy.datasets import FluxPointsDataset
from gammapy.estimators import FluxPoints
from gammapy.modeling import Fit
from gammapy.modeling.models import PowerLawSpectralModel, SkyModel

import rastropy


def dataset():
    energy = np.geomspace(0.2, 20, 27) * u.TeV
    truth = PowerLawSpectralModel(index=2.32, amplitude="1.9e-11 cm-2 s-1 TeV-1")
    error = truth(energy) * 0.1
    measured = truth(energy) + error * np.random.default_rng(42).normal(size=len(energy))
    table = Table(dict(e_ref=energy, dnde=measured, dnde_err=error))
    points = FluxPoints.from_table(table, sed_type="dnde", reference_model=PowerLawSpectralModel())
    initial = PowerLawSpectralModel(index=2.2, amplitude="2e-11 cm-2 s-1 TeV-1")
    return FluxPointsDataset(
        models=SkyModel(spectral_model=initial, name="target"), data=points, stat_type="chi2"
    )


def fit(accelerate):
    data = dataset()
    with (
        rastropy.capture_dispatch() as calls,
        rastropy.accelerate_gammapy_fits(flux_points=True) if accelerate else nullcontext(),
    ):
        result = Fit().run([data])
    if not result.success:
        raise RuntimeError(result.message)
    params = data.models.parameters
    print(f"Index {params['index'].value:.6f}, chi-square {result.total_stat:.6f}")
    for (_, implementation, kind), count in sorted(calls.items()):
        print(f"{implementation} {kind} evaluations = {count}")
    return (
        result.nfev,
        np.float64(result.total_stat).tobytes(),
        params.value.tobytes(),
        result.covariance_result.matrix.tobytes(),
        data.stat_array().tobytes(),
    )


if __name__ == "__main__":
    original = fit(False)
    accelerated = fit(True)
    if original != accelerated:
        raise RuntimeError("The fits differ")
