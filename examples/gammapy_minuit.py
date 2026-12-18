"""Fit four synthetic spectra sharing one normalization with and without batching."""

from contextlib import nullcontext

import numpy as np
from gammapy.datasets import Datasets
from gammapy.modeling import Fit

import rastropy
from examples.gammapy_profile import spectrum


def observations():
    template, _ = spectrum()
    datasets = Datasets([template[0].copy(name=f"obs-{i}") for i in range(4)])
    datasets.models = template[0].models
    for i, dataset in enumerate(datasets):
        dataset.counts.data[2] += i
        dataset.npred_signal()
    return datasets


def measure(enabled):
    spectra = observations()
    fit = Fit()
    with (
        rastropy.capture_dispatch() as calls,
        rastropy.accelerate_gammapy_covariance(shared_model=True) if enabled else nullcontext(),
        rastropy.accelerate_gammapy_fits(minuit_batch=True) if enabled else nullcontext(),
    ):
        result = fit.optimize(datasets=spectra)
    assert result.success
    return (
        (result.nfev, result.total_stat, spectra.models[0].spectral_model.norm.value),
        calls.get(("gammapy.Datasets.stat_sum", "rust", "minuit norm"), 0),
    )


if __name__ == "__main__":
    stock, original = measure(False)
    accelerated, batched = measure(True)
    np.testing.assert_array_equal(stock, accelerated)
    assert original == 0 < batched
    print(f"{batched} batched trials in {stock[0]} evaluations. Normalization {stock[2]:.8f}.")
