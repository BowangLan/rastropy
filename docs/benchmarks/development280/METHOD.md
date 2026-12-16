# Testing repeated FlatLambdaCDM construction

## The endpoints

The primary end-to-end test is the [selected lensing notebook](https://github.com/lenstronomy/lenstronomy-tutorials/blob/ef7fa1826965a5dd4b4bf0afcc263de14cbbfdd9/Notebooks/TimeDelayCosmography/cosmology_sampling_of_cosmographic_posteriors.ipynb).
See [Birrer et al.](https://arxiv.org/abs/2007.02941) for the science
context. Use the [same source extraction](../development264/lensing/replay.py)
and [dependency lock](../development275/consumer/uv.lock) as the
[earlier timing](../development275/METHOD.md). In particular use
lenstronomy 1.14.0 with hierArc 1.1.2. Run the original mock data
generation, likelihood, sampling and plotting with seed 41. The earlier
source adaptation replaces notebook installation code with imports
and selects Agg. All three lenses, 100 walkers, 100 burn-in steps and
100 production steps remain. The notebook is a simulation.

The secondary endpoint is post-processing a public cosmological chain.
[DESI DR1 full-shape cosmology](https://data.desi.lbl.gov/doc/releases/dr1/vac/full-shape-cosmo-params/)
publishes Cobaya samples for several models. Use the
[base model, DESI FS+BAO, BBN and a broad spectral-index prior](https://data.desi.lbl.gov/public/dr1/vac/dr1/full-shape-cosmo-params/v1.0/cobaya/base/desi-reptvelocileptors-fs-bao-all_schoneberg2024-bbn_planck2018-ns10/chain.1.txt).
[run.py](run.py) verifies 249,295,398 input bytes by SHA-256 and
extracts weight, H0 and omegam by name in file order. The binary64
projection has 215,280 rows with total weight 882,889. Check its
digest in every process. The three timed cases use overlapping prefixes
of 256, 2,048 and 16,384 rows in that order. An additional unscored job
checks all 215,280 rows with stock and current code.

For each row, construct the standard two-parameter Astropy model and
record the critical density and the present-day matter mass density
in g/cm³. Compute the 16th, 50th and 84th weighted percentiles of the
latter by stable sorting and returning the first sample at or above
each cumulative weight threshold. Preserve all rows, including repeats.
H0 and the supplied total matter fraction determine these two densities.
The two-parameter model omits radiation. It cannot reproduce the full
DESI likelihood or all the physics of the sampled models. No chain
convergence, burn-in or scientific inference is asserted here. The DESI
analysis contributes no additional project votes.

## Protocol fixed before public measurement

Use three separate Linux jobs, each pinned to one available logical
CPU, with the numerical thread limits and environment recorded by the
[shared scheduler](../development275/schedule.py). Each job builds
one release wheel with the locked Rust dependencies. The two Astropy
processes have no Rastropy import. Both accelerated processes import
the same wheel. Compare four configurations.

* **Stock and control** run normal Astropy independently.
* **Previous** uses `reuse_density_units()`. For the notebook it also
  enables `accelerate_lensing()` as in the previous best configuration.
* **Current** uses `accelerate_flat_models()`. It enables the same
  lensing scope for the notebook. Thus previous/current isolates the
  change in constructor behavior. Stock/current measures the combined
  change for the notebook.

Use a separate interpreter per arm and round. The first round in each
job checks correctness with dispatch observation enabled. The notebook
additionally hashes model parameters, interpolated data, shapes and
strides for every one of the 17,939 interpolation grids in order.
Require identical traces and exactly one reference initialization
followed by 17,939 Rust constructions for the current notebook. Each
DESI case enters a new scope and begins with the same reference check.
The full-chain job ends after its two correctness processes.

For the timed notebooks and prefixes, use eight further rounds, two
randomized balanced four-arm Williams blocks, seed 2752026. Each
position and ordered adjacent pair occurs twice. Include every round.
[worker.py](worker.py) measures scope entry and exit and all operations
of the task. Notebook timing starts before mock generation and ends
after drawing the figure and leaving the scopes. Report separate mock,
sampling and plotting phases. The DESI clock includes model construction,
materializing both density columns and weighted quantile calculation.
The direct vectorized NumPy calculation runs separately after each
case, including the same sorting and weighted quantiles. Report its
time as context. It performs no model construction and has no paired
speed decision. Downloads, input preparation, interpreter startup,
initial imports, compilation and result verification are excluded.
Record wall and process CPU nanoseconds and peak process RSS. RSS for
later DESI sizes includes the high water mark from earlier sizes and
their verification.

In every process compare the selected outputs against both the stock
observations in that round and the initial reference. For the notebook
include mock arrays, initial model, parameter labels, complete posterior
and log probabilities, percentiles, rendered RGBA bytes, final RNG state
and warnings. The progress display can issue a terminal diagnostic
about missing tqdm. For DESI compare density arrays by bytes to the
independent vectorized calculation, then compare hashes, layouts,
quantiles, final model representation and keys, warnings and input
identity across arms. Require restoration of watched bindings.

## Timing decisions

Use median within-round wall-time ratios for stock/control, stock/previous,
stock/current and previous/current. Use the same 10,000 bootstrap samples
of eight complete rounds for each ratio, NumPy default_rng seed 2802026,
and the 2.5th and 97.5th percentiles of the bootstrap medians. A case
is eligible for a timing decision only if the entire stock/control
interval falls in [0.95, 1.05]. A median above 1.05 with lower limit
above 1 is a gain. A median below 1/1.05 with upper limit below 1 is
a regression. Otherwise the result is inconclusive. A 100× qualification
requires the lower limit to reach 100. No multiplicity adjustment or
host-to-host generalization is intended.

## Replay

From a Linux checkout with uv, Rust, curl, taskset and unzip, supply
a fresh directory for each task. [measure.sh](measure.sh) accepts
already downloaded `lens.ipynb` or `chain.1.txt` in that directory.
The jobs may take hours. Each completed round is saved atomically.

```sh
study=docs/benchmarks/development280
out=$(mktemp -d)
for task in lens desi all; do
  bash "$study/measure.sh" "$task" "$out/$task"
done
```
