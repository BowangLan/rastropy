"""Find the normalization for a five-sigma detection on a synthetic spectrum."""

from gammapy.estimators.parameter import ParameterSensitivityEstimator

if __package__:
    from .gammapy_profile import spectrum
else:
    from gammapy_profile import spectrum


if __name__ == "__main__":
    datasets, norm = spectrum()
    norm.error = 0.35
    search = ParameterSensitivityEstimator(norm, null_value=0, n_sigma=5)
    print(f"Normalization at five sigma: {search.run(datasets):.17g}")
