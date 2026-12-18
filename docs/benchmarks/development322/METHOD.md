# Comparing the H.E.S.S. tutorial with and without a batched search

Use the [versioned Gammapy 2.2 tutorial and seven input hashes](../development292/inputs.json),
[locked environment](../development292/consumer/uv.lock) and
[public H.E.S.S. observations](https://www.mpi-hd.mpg.de/hfm/HESS/pages/dl3-dr1/).
Keep the previous [matched host design](../development320/METHOD.md).
Run the same unmodified 107 statements in a fresh process and directory
for each visit. Run a full warmup per configuration before timing. Never
select or rerun a job because of its timing.

A and B run stock without importing Rastropy. C uses the previous scopes
including shared model covariance, WStat fits and scalar sensitivity trials.
D changes just the last scope to `accelerate_gammapy_sensitivity(batch=True)`.
Build one release wheel per host. Pin each process to one CPU and set
the numerical libraries to one thread. Use eight independent jobs in
[the balanced orders](../development320/run.py). Each configuration
occurs twice in each position. Each ordered pair occurs twice consecutively.

The primary clock sums original statements and both scope edges. That
includes file I/O and excludes imports for preparation, intermediate
observation, final plot rendering and result checks. As secondary clocks
sum both flux estimates (statements 71 and 104, indexed from zero)
and, separately, 41 calls to ParameterSensitivityEstimator.run nested
within those estimates. Use the same extra timer in all four arms.
Retain wall and CPU nanoseconds and process peak RSS in KiB.

Each job must match its own first stock run on 19 checkpoint hashes,
two fit statistics, eight plots, warnings, captured streams and five
[normalized products](../development292/products.py). Require identical
trial totals and WStat coverage in C and D, with over 3,000 grid trials
only in D. A failed check precludes a speed claim.

Use the median of the eight timed within-host ratios, with 10,000 paired
bootstrap resamples, NumPy seed 3172026, and the 2.5 and 97.5 percentiles.
Require the A/B interval wholly inside 0.95 to 1.05 per boundary.
Call A/D or C/D faster if its median exceeds 1.05 and its lower bound
exceeds 1. A ratio below 0.95 with upper bound below 1 is a regression.
Other ratios are inconclusive. Only the complete A/D lower bound can
qualify this project for 100×. The other measurements are nested.

From a clean checkout on x86-64 Linux with uv, Rust, curl and unzip,
run `bash docs/benchmarks/development322/measure.sh 0 "$(mktemp -d)"`.
Repeat with a fresh directory and machine for each remaining index 1 to 7.
Set `CRAB_INPUTS` to a directory with the verified inputs for offline data.
