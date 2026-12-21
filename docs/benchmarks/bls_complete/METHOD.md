# Does wider screening help a complete ZTF eclipse search?

The [sampled experiment](../bls_wide/README.md) met the condition for
testing full grids on Linux x86-64. Its two error-weighted settings
improved consistently. The equal-weight likelihood search did not
clear 5% on any host. This follow-up asks whether the work saved
survives all the other operations on complete grids. It reuses these
33 known systems and cannot independently estimate transfer to a
new population.

## Freeze the workload

Use [the original detections](../keller_sample/epochs.csv) of all 33
systems, both [period bands](../../../benchmarks/keller_bls.py)
and both scores, with either equal weights or the reported magnitude
errors. Do not cut stars or periods. There are 428,950,215 periods
per setting, 1,715,800,860 in one pass and 6,863,203,440 across both
implementations and both repeats. The primary outcome for each
setting is **total CPU time over the 33 stars**. The pooled total
weights each setting once and is descriptive only.

Use the existing AVX2/FMA implementation and a second build from the
same checkout with `--cfg rastropy_bls_wide_trial`. Both use release
optimization, standard floating-point settings, one logical CPU and one
worker. The latter build counts periods processed by the AVX-512F
path. We check that count separately using the monotone sequence of bin
counts and each star's eligibility. A small number of periods may
require sparse processing. On a machine missing any of the three CPU
features, record only the hardware and withhold the complete result.

Assign stars to five jobs by index modulo five. For each star visit
all four settings in cyclic order, rotating by job and position in
job. For each setting use four separate processes in the order given
by [the schedule](study.py). Each star gets a Williams square covering
all four orders. Across the four settings for that star every arm
occupies every position once and every ordered pair of different arms
appears once in consecutive positions inside a setting. This balance
does not hold for each setting separately. Keep every visit and the
start of any failed worker. No automatic retries or excluded rounds.
Require 528 completed visits for conclusions about the complete sample.

Use the [earlier timing boundary](../weighted_bls/METHOD.md).
Include reading and preparing a star, grid and model construction, scope
entry and exit, `power`, finding the first maximum, the winning transit
mask and candidate extraction on both bands. Exclude process startup,
imports, validation, comparison with the published period and logging.
Record elapsed time and process peak resident memory as well. Peak RSS
includes imports and verification.

## Correctness before timing

The four paths for each star and setting must agree on all eight
float64 periodogram fields, array layouts and ownership, the first
maximum and every equal peak, masks, band choice and subsequent cuts.
Check the photometry, model, returned field identities and bindings.
Check the installed binary, Python and extension versions, warnings,
real Rust route and trial counts for every visit. No undefined fit is
expected in this population. Stop the job on a discrepancy and retain
the journal. The first Rust worker supplies a provisional record only.

Separately replay the journal against the complete original Astropy
answers from [likelihood](../bls_screen/README.md), [depth
SNR](../bls_objective/README.md) and [both weighted
searches](../weighted_bls/METHOD.md). We already inspected the equal
weight and most weighted records when designing this study. The
remaining weighted reference job may finish later. An unverified
reference prevents a parity or speed conclusion. Compare the actual
stored arrays by SHA-256, including all finite fields, and recompute
the winners and tied memberships. Recheck independent grid counts and
the exact period-array digests. See [the numerical proof](../bls_wide/PROOF.md)
for prerequisites. A finite corpus cannot establish equality on other
grids or CPUs.

## Decision rule

Use [the original stratified draws](../keller_sample/analysis.py),
10,000 matched resamples of stars within job with seed 3832026.
Calculate AVX2 time divided by AVX-512 time as a ratio of sums and
separately the median of the 33 paired ratios. Report linear 2.5th
and 97.5th percentiles for each estimator. These intervals reflect
the mix of these stars on these machines. They do not quantify
uncertainty across all computers, volumes or scientific populations.

For a given estimator and clock, withhold a speedup unless both
primary/repeat intervals stay inside 0.95–1.05. A median or total
ratio above 1.05 with lower bound above 1 is faster. Below 0.95 with
upper bound below 1 is slower. Otherwise report inconclusive. Always
show totals, controls and machine-specific outcomes. Treat the four
primary settings separately without inferring a population effect
from a single favorable comparison.

Consider enabling the path for a weighting and objective only if all
reference and dispatch checks pass, the complete CPU ratio of totals
for that setting qualifies as faster and no individual job has a
stable slowdown for that setting. Apply the same total-time rule
within each job. A slower qualified median paired CPU result also
blocks promotion. Make no extrapolation to sparse grids, ARM or older
processors. Allow a more conservative choice if compiler or CPU
differences make dispatch unsafe.

## Reproduce

Use the measuring commit, uv 0.13.13, Rust 1.100.1 and a clean clone
on Linux x86-64. A rehearsal visits the first target on one job with
the dates rescaled to six days and uses one call per solver, including
stock Astropy. It contributes no timings. The second command measures
one of the five jobs. Each invocation uses a new directory.

```sh
bash docs/benchmarks/bls_complete/measure.sh /tmp/complete-rehearsal 0 practice
bash docs/benchmarks/bls_complete/measure.sh /tmp/complete-measured 0 measure
```
