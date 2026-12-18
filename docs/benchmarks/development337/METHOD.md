# Batched WStat in the H.E.S.S. Crab tutorial

Repeat the [joint fit study](../development333/METHOD.md) on eight
hosted jobs. Use its [unmodified tutorial and input files](../development292/inputs.json)
and [locked environment](../development292/consumer/uv.lock). All 107
statements run with Gammapy 2.2 and Astropy 7.2.4. Build one release
wheel per host, pin each process to one logical CPU and set numerical
thread counts to one. Use a fresh working directory and interpreter per
visit. Run the complete four-way sequence once to warm up and once to
measure, with no timing-based exclusions or retries.

* A and B use the original packages without importing Rastropy.
* C enables shared covariance, batched sensitivity, flux points and
  joint fitting, matching the previous configuration on this build.
* D adds `batch=True` to `accelerate_gammapy_fits`. This groups ON/OFF
  observations at a single trial normalization during confidence
  searches and fixed scans. It leaves the solver and trial order intact.

The [schedule](../development320/run.py) uses each configuration twice
in every position. Each ordered adjacent pair occurs twice. Check all
19 checkpoint hashes, aliases included, two final fit statistics, eight
plots, captured streams, warnings and five normalized products within
each host. Require the same counts of reference and accelerated
individual WStat evaluations across C and D. Require a positive number
of batched totals in D only. A failed check disqualifies the comparison.

## Clocks and analysis

The primary time is the sum of 107 statement clocks and both scope
edges. This includes data loading and product writes. Preparation,
intermediate snapshots, final plot rendering and checks are outside
these clocks. Report wall and process CPU time, plus the process peak
RSS including validation. Report the two nested FluxPointsEstimator.run
calls for the original and regrouped energy bins separately and together
(clock entries 72 and 105, statement indices 71 and 104). Only the full
tutorial contributes to the existing Gammapy project vote.

Use the median of the eight timed within-host ratios. Draw 10,000
bootstrap samples of eight whole hosts with replacement with NumPy
default_rng(3172026), using the 2.5 and 97.5 percentiles of the medians.
If A/B does not stay within 0.95–1.05 over the entire interval, withhold
speed claims at that boundary. A/D and C/D are faster if the median is
above 1.05 and the lower bound above 1, slower if the median is below
0.95 and the upper bound below 1, and inconclusive otherwise. Require a
lower bound above 100 for a 100× vote. No population weighting follows.

## Reproduction

Use the measured revision on x86-64 Linux with uv, Rust, curl and unzip.
Run the following for each slot from 0 through 7 on independent hosts.
Set CRAB_INPUTS to the directory of the checked files to reuse local data.

```sh
bash docs/benchmarks/development337/measure.sh 0 "$(mktemp -d)"
```
