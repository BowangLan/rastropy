# Lens likelihoods and cosmographic posteriors

## Complete project

Replay the [original cosmography notebook](https://github.com/lenstronomy/lenstronomy-tutorials/blob/ef7fa1826965a5dd4b4bf0afcc263de14cbbfdd9/Notebooks/TimeDelayCosmography/cosmology_sampling_of_cosmographic_posteriors.ipynb)
in the [locked environment](../development275/consumer/pyproject.toml).
Use the [same extractor](../development264/lensing/replay.py), seed 41,
three simulated lenses, 10,000 draws per distance, 100 walkers,
100 burn-in and 100 production steps, 100 grid intervals and corner plot
as the [prior study](../development281/METHOD.md). Use Agg and installed
packages. Time mock generation, sampling and rendering through canvas
draw and scope exit. Exclude startup, setup imports, input download,
notebook extraction and validation. This notebook keeps its single
place in the [project panel](../../workflow-mix.md).

## Real two-distance data

Use every row of each [H0LiCOW public distance chain](https://github.com/shsuyu/H0LiCOW-public/tree/57cf97357e16a94ba0065472bd4185cfbc604aa3/h0licow_distance_chains).
The redshifts follow the [collaboration's likelihood code](https://github.com/shsuyu/H0LiCOW-public/blob/57cf97357e16a94ba0065472bd4185cfbc604aa3/MontePython_cosmo_sampling/likelihoods/timedelay_6lenses/__init__.py).
Check file digests, column order and row counts. Do not thin, randomize,
refit, bin or remove samples.

| Size | Lens | Rows | Lens redshift | Source redshift | Source papers |
|---|---|---:|---:|---:|---|
| Medium | SDSS J1206+4332 | 67,570 | 0.745 | 1.789 | [Birrer et al.](https://ui.adsabs.harvard.edu/abs/2019MNRAS.484.4726B/abstract) |
| Large | RXJ1131−1231 | 500,000 | 0.295 | 0.654 | [Chen et al.](https://ui.adsabs.harvard.edu/abs/2019MNRAS.490.1743C/abstract), [Suyu et al.](https://ui.adsabs.harvard.edu/abs/2014ApJ...788L..35S/abstract) |
| Super | PG 1115+080 | 3,626,960 | 0.311 | 1.722 | [Chen et al.](https://ui.adsabs.harvard.edu/abs/2019MNRAS.490.1743C/abstract) |

Time the [example](../../../examples/lens_posterior.py) from opening the
local file through parsing, fitting lenstronomy's SciPy Gaussian KDE,
constructing 32 Astropy FlatLambdaCDM models and producing a four-column
float64 array. Use H0 values equally spaced from 64 to 80 km/s/Mpc with
matter fraction 0.3. Compute the deflector, source and deflector-to-source
angular diameter distances in Mpc and the time-delay distance
`(1 + zd) * Dd * Ds / Dds`. Evaluate the log density separately at
each prediction. Record a split immediately after parsing. Exclude
output serialization. All input files are warm after verification.

These are diagnostics on real distance posteriors. The unweighted KDE
and one-dimensional scan do not implement the [collaboration's cosmological
inference](https://arxiv.org/abs/1907.04869). The systems differ, so their
times cannot isolate the effect of sample count. They add no project votes.

## Execution and decisions

One public Linux job per task. Pin one logical CPU and one numerical thread.
Use one release wheel and the same locks across arms. Stock and control
run without importing Rastropy. Previous enables flat models and Hubble
scales plus the lensing grid and lensing distance scopes for the notebook.
Current enables the same scopes plus `accelerate_lensing_kde()`. The
incremental comparison therefore measures the effect of this downstream
integration. It cannot be attributed to Astropy alone.

Use a fresh interpreter per visit. Run one unscored round with dispatch
counts and ordered traces, then eight scored rounds in two four-arm
balanced blocks, seed 2752026. Include scope entry and exit in wall and
CPU time. Report peak RSS including setup and validation. Record all
visits. A failed comparison stops that job. Keep incomplete records.

Compare all recorded results against the first stock run within each
job. For the notebook require exact hashes for mock inputs, all draws
and log probabilities, final RNG state and plot pixels, and compare
labels, percentiles, metadata and warnings. During the unscored round
compare all 17,939 model and grid observations and a digest of the 53,817
ordered triples of input distances and scalar log likelihoods. For each
observed lens compare input arrays, the full 32 × 4 result and warnings.
Require binding restoration, the [expected dispatch](study.py), one
preparation per lens, and at least 99% native KDE calls in the current
audit. No timing is credited for a failed check.

Use the median of paired wall-time ratios, 10,000 percentile bootstrap
resamples of whole rounds and seed 2802026. The 95% stock/control
interval must lie within [0.95, 1.05]. Otherwise comparisons for that
row are inconclusive. For stable controls a gain needs a median above
1.05 and a lower limit above 1. A regression needs a median below
1/1.05 and an upper limit below 1. The 100× threshold requires a
lower limit of at least 100 on the complete operation. Nested phases
use their own controls. Intervals assume exchangeable rounds on that
machine. They omit cross-machine and population uncertainty.

Run `bash docs/benchmarks/development289/measure.sh notebook "$(mktemp -d)"`
from a clean Linux checkout. Replace `notebook` with `medium`, `large` or
`super` for the data studies. Use separate output directories.
