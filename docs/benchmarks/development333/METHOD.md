# Comparing the H.E.S.S. tutorial with and without shared spectrum integrals

Use the [versioned Gammapy 2.2 tutorial and seven input hashes](../development292/inputs.json),
[locked environment](../development292/consumer/uv.lock) and
[public H.E.S.S. observations](https://www.mpi-hd.mpg.de/hfm/HESS/pages/dl3-dr1/).
Keep the previous [matched host design](../development320/METHOD.md).
Run the same unmodified 107 statements in a fresh process and directory
for each visit. Run a full warmup per configuration before timing. Never
select or rerun a job because of its timing.

A and B run stock without importing Rastropy. C uses the existing scopes
for shared covariance, WStat fitting, flux points and batched sensitivity trials.
D changes just the fit scope to `accelerate_gammapy_fits(flux_points=True, joint=True)`.
Build one release wheel per host. Pin each process to one CPU and set
the numerical libraries to one thread. Use eight independent jobs in
[the balanced orders](../development320/run.py). Each configuration
occurs twice in each position. Each ordered pair occurs twice consecutively.

The primary clock sums original statements and both scope edges. That
includes file I/O and excludes imports for preparation, intermediate
observation, final plot rendering and result checks. The second clock covers just the joint fit across all four
observations (statement 63, indexed from zero, clock 64). Retain both
wall and CPU nanoseconds. The independent trial audit and the
observation-count scaling study have no weight in the total.

Each job must match its own first stock run on 19 checkpoint hashes,
two fit statistics, eight plots, warnings, captured streams and five
[normalized products](../development292/products.py). Require unchanged
dispatch counts for sensitivity and flux points between C and D.
D must have at least one Rust joint WStat evaluation, shared spectral
integral and Rust joint covariance update. C must have none of those.
A failed check precludes a speed claim.

Use the median of the eight timed within-host ratios, with 10,000 paired
bootstrap resamples, NumPy seed 3172026, and the 2.5 and 97.5 percentiles.
Require the A/B interval wholly inside 0.95 to 1.05 per boundary.
Call A/D or C/D faster if its median exceeds 1.05 and its lower bound
exceeds 1. A ratio below 0.95 with upper bound below 1 is a regression.
Other ratios are inconclusive. Only the complete A/D lower bound can
qualify this project for 100×. The other measurements are nested.

From a clean checkout on x86-64 Linux with uv, Rust, curl and unzip,
run `bash docs/benchmarks/development333/measure.sh 0 "$(mktemp -d)"`.
Repeat with a fresh directory and machine for each remaining index 1 to 7.
Set `CRAB_INPUTS` to a directory with the verified inputs for offline data.
