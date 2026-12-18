# Minuit normalization fits in the H.E.S.S. Crab analysis

[Workflow](../../../.github/workflows/crab-minuit.yml) ·
[Driver](run.py) · [Worker](worker.py) · [Trial observer](audit.py)

Use the [original 107 statements and four H.E.S.S. exposures](../development292/inputs.json)
with [locked dependencies](../development292/consumer/uv.lock). Repeat
the [map study](../development344/METHOD.md) with its map copy option
available in both accelerated arms. Each of eight Linux jobs builds a
release wheel, pins each process to one CPU and limits numerical threads
to one. Each arm uses a new interpreter and directory with offline data
and a noninteractive plotting backend. Run the [balanced order](../development320/run.py)
once to warm up and once for measurement. Keep all timings.

* A and B run Gammapy 2.2, Minuit and Astropy 7.2.4 without Rastropy.
* C activates the previous settings for covariance, sensitivity, WStat
  profiles, shared normalization scans, flux and joint fitting, regions,
  map copying and WCS copying.
* D adds `minuit_batch=True` to `accelerate_gammapy_fits` on the same
  build. It permits Rust to combine observations within a trial of a
  shared source normalization. Gammapy and Minuit still choose each trial.

## Measurements

The primary clock sums the statement times and scope entry and exit.
Include file access, fitting, plotting and the operations inside both
estimators. Exclude interpreter startup, imports prepared before scope
entry, observation code between statements, final plot encoding and
verification. Record process CPU in parallel and peak process RSS
including checks. Run with dispatch accounting in both accelerated arms.

Secondary clocks cover the two flux estimators (statements 71 and 104),
their energy slicing calls and the matching four-spectrum normalization
optimizations. Use Python 3.12 local monitoring events at entry and
return from Gammapy's original Fit.optimize for each such fit. This
diagnostic excludes the outer Rastropy method guard. Both the estimator
and full clocks include the guard. Also keep each optimizer's function
evaluation count. These nested clocks add no independent project votes.

Require equality at 19 selected checkpoints including recorded aliases,
both final statistics, warnings, captured streams, eight rendered plots
and five normalized products within each host. Compare objective
evaluation counts for each fit. Require WStat, joint, grid, region,
map and WCS activity in C and D. Require Minuit batching only in D.
The batched trial can reduce the number of model and covariance accesses.
Check bindings and the deepcopy registry on exit. Reject mismatched
visits. A separate untimed replay compares the return of every
MinuitLikelihood.fcn in the selected fits to stock, including previously
held map and covariance references and the retained objective binding.

## Decision

Use medians of eight within-host ratios. Draw 10,000 bootstrap samples
of eight whole hosts with NumPy default_rng(3172026) and report central
95% percentile intervals. Withhold both speedups when the stock repeat
interval extends outside 0.95–1.05. An improvement needs a median above
1.05 and a lower bound above 1. A regression needs a median below 0.95
and an upper bound below 1. The full tutorial alone is eligible for
the project comparison. A 100× vote needs a lower bound above 100.
