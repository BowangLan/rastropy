"""Scan one synthetic ON/OFF spectrum with the unmodified Gammapy API."""

import numpy as np
from gammapy.datasets import Datasets, SpectrumDataset, SpectrumDatasetOnOff
from gammapy.maps import MapAxis, RegionGeom
from gammapy.modeling import Fit
from gammapy.modeling.models import PowerLawSpectralModel, ScaleSpectralModel, SkyModel


def spectrum():
    axis = MapAxis.from_energy_bounds("1 TeV", "10 TeV", nbin=6, name="energy")
    region = RegionGeom.create("icrs;circle(83.6,22.0,0.2)", axes=[axis])
    source = ScaleSpectralModel(PowerLawSpectralModel())
    data = SpectrumDataset.create(region, name="synthetic")
    data.mask_safe.data[:, 0, 0] = [False, True, True, True, True, True]
    data.exposure.data[...] = 1e9
    data.counts.data[:, 0, 0] = [6, 5, 4, 2, 1, 0]
    off = data.counts.copy()
    off.data[:, 0, 0] = [18, 12, 9, 5, 2, 0]
    dataset = SpectrumDatasetOnOff.from_spectrum_dataset(
        dataset=data, acceptance=1.0, acceptance_off=12.0, counts_off=off
    )
    dataset.models = SkyModel(spectral_model=source, name="source")
    dataset.npred_signal()
    source.norm.scan_values = np.linspace(1.01, 2.0, 12)
    return Datasets([dataset]), source.norm


if __name__ == "__main__":
    datasets, norm = spectrum()
    profile = Fit().stat_profile(datasets, norm)
    for value, stat in zip(profile["source.spectral.norm_scan"], profile["stat_scan"], strict=True):
        print(f"{value:.17g} {stat:.17g}")
