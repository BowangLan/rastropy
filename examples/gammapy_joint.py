"""Scan the common spectral index of four synthetic ON/OFF observations."""

import numpy as np
from gammapy.datasets import Datasets, SpectrumDataset, SpectrumDatasetOnOff
from gammapy.maps import MapAxis, RegionGeom
from gammapy.modeling import Fit
from gammapy.modeling.models import PowerLawSpectralModel, SkyModel


def observations():
    energy = MapAxis.from_energy_bounds("1 TeV", "10 TeV", nbin=8, name="energy")
    region = RegionGeom.create("icrs;circle(83.6,22.0,0.2)", axes=[energy])
    data = Datasets()
    for i in range(4):
        on = SpectrumDataset.create(region, name=f"visit-{i}")
        on.mask_safe.data[...] = True
        on.mask_safe.data[i] = False
        on.exposure.data[...] = 1e9 * (i + 1)
        on.counts.data[:, 0, 0] = np.arange(9, 1, -1) + i
        off = on.counts.copy()
        off.data[...] *= 2
        data.append(
            SpectrumDatasetOnOff.from_spectrum_dataset(
                dataset=on, acceptance=1.0, acceptance_off=4.0 + i, counts_off=off
            )
        )
    spectrum = PowerLawSpectralModel(index=2.1, amplitude="1e-11 cm-2 s-1 TeV-1")
    data.models = [SkyModel(spectral_model=spectrum, name="source")]
    spectrum.index.scan_values = np.linspace(1.6, 2.6, 13)
    return data, spectrum.index


if __name__ == "__main__":
    datasets, index = observations()
    result = Fit().stat_profile(datasets, index)
    for value, stat in zip(result["source.spectral.index_scan"], result["stat_scan"], strict=True):
        print(f"{value:.17g} {stat:.17g}")
    print(f"Restored index {index.value:.17g}")
