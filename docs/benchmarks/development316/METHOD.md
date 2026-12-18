# SDSS and solar continuum protocol

## Guide

Run the selected [Specutils quickstart](https://github.com/astropy/specutils/blob/83e8b94eb3c46e16ad62c856470b90d8cd374bcc/docs/index.rst#L83-L145)
with its [SDSS DR20 spectrum](https://dr20.sdss.org/sas/dr20/spectro/sdss/redux/26/spectra/1323/spec-1323-52797-0012.fits).
Use the [existing guide runner](../../../benchmarks/spectroscopy.py)
without changing its 24 statements, two 100 dpi PNG renders, nonlinear
optimizer, units, axes or final equivalent-width measurement. It verifies
the guide and spectrum hashes, preloads a private download cache and
disables network use in the guide. See [SDSS acknowledgements](https://www.sdss.org/collaboration/citing-sdss/).

The clock includes the scope, the original file read through Astropy,
creation of the spectrum, both plots, continuum fit, division, spectral
region selection, measurement, collection of the guide's observations
and figure cleanup. Compare all 12 products, including headers of the
observation record, array bytes, axes, display pixels via complete PNG
bytes, output streams and warnings. The primary result uses 32 measured
rounds to replace an inconclusive stock control in the [older study](../development268/README.md).
It remains one project in the [fixed selection](../../workflow-mix.md).

## Solar atlas

Use the [IAG solar flux atlas](https://www.astro.physik.uni-goettingen.de/research/flux_atlas/)
from [Reiners et al.](https://ui.adsabs.harvard.edu/abs/2016A%26A...587A..65R/abstract).
Use the same checked [reader and scaling](../../../benchmarks/spectroscopy.py)
as before. Center 32,768 and 262,144 sample cuts by floor division,
then process all 4,057,462 samples. Map each wavenumber range to
[−1, 1]. Input preparation and loading are outside these in-memory clocks.
Each size runs 12 measured rounds. The sizes overlap. No solar case
counts as an additional project.

Fit a cubic trend to the normalized flux with
[Astropy's linear least squares fitter](https://docs.astropy.org/en/stable/modeling/fitting.html)
and subtract the fitted model. Compare parameters, domain, window,
residuals, complete fitter diagnostics and warnings. This is a new
linear fit, separate from the nonlinear optimizer used in the guide
and in the older atlas study. Use the same solver within each comparison.

Also measure two operations separately on a model prepared by the
stock linear fitter. Evaluate `model(x)` and build the basis with
`model.fit_deriv(x, *parameters)`. Compare shape, dtype, strides,
flags and exact bytes of the result and its array owner. The complete
fit already includes these operations. Never add their times to it.

| Task | Medium batch | Large batch | Full batch |
|---|---:|---:|---:|
| Linear fit and residual | 8 | 1 | 1 |
| Basis | 64 | 8 | 2 |
| Evaluation | 64 | 8 | 2 |

Use one scope per batch. Divide the elapsed and CPU times by the batch
count. Observe the final result of each batch outside the clock. The
earlier calls are timed and counted on validation but their intermediate
results are discarded. Check the source arrays and prepared parameters
before and after each batch.

## Pairing and decisions

Use four processes pinned to one logical CPU per job, with single-threaded
math libraries. Two run the untouched packages without importing Rastropy.
The third enables the existing nonlinear Jacobian scope. The fourth adds
`models=True` on the same release wheel. The previous mode has no active
numerical optimization on a linear fit. This measures the effect of
enabling the option and does not compare different compiler builds.

Use one excluded warmup in each process, checking dispatch counts.
Then run [balanced blocks](../development275/schedule.py) of four rounds
with seed 2752026. Include setup and restoration of scopes in the clock.
Exclude package imports, input verification, explicit garbage collection
before each batch, post-call comparisons and interprocess communication.
Peak RSS is cumulative per process, including startup, validation and all
tasks. No cold disk or import performance claim. Require exact agreement
with the stock warmup on this host at every visit. Stop on a mismatch,
retain failures and never select rounds by timing.

Report the median of paired wall-time ratios with percentile 95% bootstrap
intervals over 10,000 matched resamples, seed 3162026. The stock divided
by repeat interval must lie inside [0.95, 1.05] before any speed decision.
A gain requires a point estimate above 1.05 and lower bound above one.
A slowdown requires a point estimate below 0.95 and upper bound below
one. Apply the rule separately against stock and the previous mode.
For any 100× vote require the complete guide, a stable repeat and a
lower confidence bound of at least 100.
