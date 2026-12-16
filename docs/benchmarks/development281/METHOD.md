# Hubble scales and interpolated angular distances

## Endpoints

The primary endpoint repeats the [original three-lens notebook](https://github.com/lenstronomy/lenstronomy-tutorials/blob/ef7fa1826965a5dd4b4bf0afcc263de14cbbfdd9/Notebooks/TimeDelayCosmography/cosmology_sampling_of_cosmographic_posteriors.ipynb)
from [the earlier experiment](../development280/METHOD.md). Use the
same extraction, seed 41, mock lens draws, likelihood, sampler, burn-in,
production steps and figure rendering. Keep lenstronomy 1.14.0 and
hierArc 1.1.2 in the [locked environment](../development275/consumer/uv.lock).
The two secondary endpoints isolate the new paths.

* For the [DESI DR1 chain](https://data.desi.lbl.gov/doc/releases/dr1/vac/full-shape-cosmo-params/),
  keep the exact [input and extraction](../development280/run.py).
  For each H0 and matter fraction construct a flat model and save
  dimensionless h, Hubble distance in Mpc and Hubble time in Gyr.
  Keep duplicate rows. The weight column stays in the input but does
  not enter these quantities. Use prefixes of 256, 2,048 and 16,384
  samples. Separately check the complete 215,280 rows once per
  implementation without a timing decision.
* Use [SDSS DR7 spectroscopic redshifts](https://arxiv.org/abs/1004.1167)
  from the [archived quasar catalog](https://das.sdss.org/va/qsocat/dr7qso.dat.gz)
  and [checked reader](../../../benchmarks/prepare_sdss_dr7.py).
  Preserve the original order and the reader's float32 projection,
  widening to float64 before analysis. For each case construct
  FlatLambdaCDM with H0 = 70 km/s/Mpc and Om0 = 0.3 and create
  a lenstronomy comoving distance grid with 1,024 intervals through
  redshift 6. For each source compute angular diameter distances
  from the observer and from a hypothetical foreground plane at
  redshift 0.05. Use the first 1,024, first 16,384 and all 105,783
  quasars. The input range is approximately 0.0645 to 5.4608.
  The distances use linear interpolation. No foreground lens
  associations or inference about these objects are implied.

Prefix sizes overlap. Neither supplementary endpoint contributes an
additional project vote. No inference about unobserved workloads follows
from the number of samples.

## Comparisons fixed before the hosted runs

Use separate public Linux jobs for the notebook, DESI prefixes,
SDSS catalog and the full DESI check. In each job pin one logical
CPU and use one numerical thread. Build one release wheel. Run each
round and configuration in a fresh interpreter. The reference processes
have no Rastropy import. The configuration called previous uses the
same wheel with only the previously published accelerators enabled.

| Workload | Stock and control | Previous | Current |
|---|---|---|---|
| Notebook | Unmodified packages | Flat models and lensing grid | Previous plus Hubble scales and scalar distance queries |
| DESI | Astropy | Flat models | Previous plus Hubble scales |
| SDSS | Unmodified packages | Lensing grid | Previous plus scalar distance queries |

Start with one unscored round. Only that round uses dispatch counters
and the notebook grid trace. The [protocol checks](protocol.py)
specify exact counts, including the initialization calls through
Astropy. Demand identical notebook results across arms and rounds,
including all draws, log probabilities, recorded random state, warnings
and rendered pixels. Compare the full ordered grid trace in the first
round. Catalog checks include all column bytes, shapes, strides, data
types, warnings, input hashes, final model representation and field
order. Check binding restoration, isolation, versions and input integrity.

For each scored workload follow the initial round with eight further
rounds in two randomized balanced four-arm blocks using the
[previous scheduler](../development275/schedule.py) and seed 2752026.
Each position and ordered transition inside a round occurs twice.
Keep every completed round. Require all rounds to pass.

The wall and process CPU clocks in [worker.py](worker.py) include scope
entry and exit, model and grid construction and the calculations above.
The notebook clock begins before mock data generation and ends after
rendering and scope exit. Exclude environment setup, package imports
before scope entry, input loading, verification and output reporting.
Lazy imports in a scope count. Record peak RSS. Later prefixes in the
same process include earlier memory high water marks.

After each catalog case check the results by an independent call path.
DESI uses direct NumPy calculations on the rates with the same unit
factors. SDSS uses the two original vector methods on the constructed
interpolator after the scopes exit. These separate timings provide
context. They reuse prepared inputs and, for SDSS, the existing grid.
Neither enters the speed decision.

## Decisions

Use the [prior comparison rule](../development280/METHOD.md#timing-decisions)
unchanged. Measure the median of within-round ratios and a percentile
interval using 10,000 resamples of the eight paired rounds, seed 2802026.
The entire 95% stock/control interval must lie in [0.95, 1.05].
Otherwise every comparison for that case is inconclusive. A gain requires
a median above 1.05 and lower limit above 1. A regression requires a
median below 1/1.05 and upper limit below 1. The lower limit must reach
100 to qualify at 100×. Interpret intervals within each job without
a multiple-comparisons adjustment.

## Replay

From the measured checkout on Linux with Rust, uv, unzip, curl and
taskset, allow up to several hours. The [launcher](measure.sh) reads
a local `lens.ipynb`, `sdss-dr7qso.dat.gz` or `chain.1.txt` in the job folder when present
and checks the input hashes in all cases.

```sh
study=docs/benchmarks/development281
out=$(mktemp -d)
for task in lens desi sdss all; do
  bash "$study/measure.sh" "$task" "$out/$task"
done
```
