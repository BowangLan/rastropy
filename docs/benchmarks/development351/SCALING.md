# Scaling the number of ON/OFF spectra in Fit.optimize

Use the [same H.E.S.S. inputs](../development292/inputs.json), software
and thread limits as the [tutorial](METHOD.md). Use its first 63
statements to prepare four observations outside the measured interval.
Fit a ScaleSpectralModel with one free normalization and a fixed power
law of index 2.6, amplitude 3.45e-11 cm⁻² s⁻¹ TeV⁻¹ and 1 TeV reference.
Use 4, 32 and 256 spectra of 27 energy bins, cloning the same four
responses cyclically under distinct names. These are workload sizes,
not independent measurements of the sky.

Each [job](../../../.github/workflows/crab-minuit-size.yml) runs a
different size. Use a single process pinned to one CPU. Start with
one unscored ABCD round, then the eight [balanced orders](../development320/run.py).
Use fresh data and a fresh Fit on each visit. Include all scope entry
and exit costs in the Fit.optimize clock. Exclude creating the data
and fitter, garbage collection beforehand, and all checks afterwards.
Record dispatch in every arm. A and B are stock. C enables per-spectrum
WStat and shared covariance. D also enables Minuit batching.

Require identical status, message, evaluation count, parameter values,
objective, Minuit covariance, warnings and observed array digests.
Check the callback retained by Minuit and the number of WStat calls.
Require the Rust batch only in D. Keep all observations, including
unsuccessful controls. Record process peak RSS including preparation.
Apply the tutorial's median paired ratios, 10,000 resamples, seed and
thresholds separately for each size, resampling eight rounds within
its host. Treat these as supplementary measurements.
