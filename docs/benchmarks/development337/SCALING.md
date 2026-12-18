# Varying the number of spectra in a normalization scan

Run the original tutorial through statement 62 inclusive to prepare four
[H.E.S.S. observations](../development292/inputs.json) on their actual
27 reconstructed energy bins. For each visit make 4, 32 or 256 spectra
by copying those observations in order, assigning independent names and
keeping the four measured responses. Only four observations are independent.
Use a shared scale factor on a power law with index 2.6 and amplitude
3.45e-11 per square centimetre, second and TeV at 1 TeV.

The scale parameter begins at its default value and error. In this
revision the shared covariance scope supports the integer zero variance
of a new model. Both accelerated arms use this addition. The
[full tutorial](METHOD.md) runs on the preceding revision.

Measure a complete `Fit.stat_profile` with 25 linearly spaced scale
values from 0.45 through 1.85. Include both scope edges. Exclude
file preparation, construction, model assignment and validation.
Compare the original packages twice (A and B), shared covariance with
the existing per-observation WStat path (C) and the same configuration
with batched WStat (D). Use a single pinned process per size, one
ABCD warmup and eight measured rounds in the [balanced orders](../development320/run.py).
No timing-based retries or exclusions. Use the same analysis and
control thresholds as the tutorial, resampling whole rounds within
each fixed host. Only the full tutorial enters project comparisons.

Compare result arrays, masks, input counts, last predictions and cache
values, restored parameter values, covariance matrices and warnings at
each visit. Require one reference statistic per spectrum and 24 native
evaluations per spectrum for C and D. Only D may batch the 24 totals.

Use separate hosts with the same tools as the main study.

```sh
bash docs/benchmarks/development337/scaling.sh 4 "$(mktemp -d)"
bash docs/benchmarks/development337/scaling.sh 32 "$(mktemp -d)"
bash docs/benchmarks/development337/scaling.sh 256 "$(mktemp -d)"
```
