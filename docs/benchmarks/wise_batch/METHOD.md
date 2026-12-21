# Can we spend less time reviewing infrared light curves?

We know the results of both [the original flare search](../infrared_survey/README.md)
and [the follow-up experiment](../infrared_alerts/README.md).
In the latter, fitting alone took 0.42 of the 3.28 CPU seconds with Rastropy.
Before timing the new code we compared its answers with the recorded
57,154 fits. We also reproduced the full 823-host CSV locally with
the original and batched programs. This is a performance study on
previously examined data. We do not change the scientific cuts.

## Compare four ways to run the same search

| Solver | Review one light curve at a time | Review light curves in batches |
|---|---|---|
| Astropy 7.2.4 | Original example | Same fits, batched selection |
| Rastropy | Change one import | Change both steps |

Use the [published full preview](https://github.com/BowangLan/rastropy/releases/tag/preview-20261221-c4cadf2),
NumPy 2.5.5 and CPython 3.12.16 on Linux x86-64. Each group gets
a separate hosted runner. Use one logical CPU, a single thread and
a new process for each visit. Compare only arms within the same group.

1. **Observed hosts.** Start with the same local FITS file for all
   823 published positions. Include reading it, selecting exposures,
   stacking visits, fitting both bands, selecting runs and single-visit
   alerts and writing the entire review CSV. Write a new file on each
   visit and close it before stopping the clock. Keep the system's
   normal file cache. This is a warm-file test, without an fsync
   requirement. The common writer must match
   [the original example](../../../examples/wise_followup.py).
2. **Single-visit experiment.** Start from the same prepared matched
   pairs. Include the [unchanged calendar and injections](../infrared_alerts/METHOD.md),
   all original and injected light curves, both fits, candidate
   selection, review and counting every outcome. No file I/O in this
   interval. This is different work from the observed-host job.

Record preparation, fitting, selection and finalization separately.
Finalization is CSV writing or the original outcome counter. Never
include Python startup, imports, input construction outside the
specified job, verification, logging, baseline comparison or plotting.
Report CPU and wall time in seconds and process peak RSS. Memory includes
startup and timed work. Run all design checks outside the intervals.

## Conditions for a valid comparison

Run each of the four arms once without a clock. Record detailed dispatch
for the two Rust arms. Require every requested fit to run in Rust.
Check binding and input state, the installed public wheel, one CPU and
matching numerical libraries. Compare every array's bytes and layout
for the prepared photometry, fitted edges and baseline masks. Also
check all three baseline numbers, gate decisions, selected intervals,
flux peaks, dates, scores, follow-up alerts and either output CSV bytes
or all outcome and calendar counts. Require agreement with the first
unmodified Astropy visit for every control and timed visit. Cross-check
all fits against the prior single-visit archive. For observed hosts the
unrounded magnitude conversion can vary by CPU, so use the same
machine for all comparisons and retain the actual CSV. Run the
[independent scalar checks](../infrared_alerts/audit.py) on untimed
answers. Reject warnings, changed observation order or unmatched counts.

## What counts as a speedup?

Each of the four arms has an independent repeat. After an unscored
warm-up per arm and repeat, measure eight fresh processes per round.
Use three blocks of eight rounds for the short file job and one for
the longer experiment. Each block balances the eight positions and
all 56 ordered pairs of distinct arms in consecutive positions.
Keep incomplete work on failure. No timing retries or outlier removal.

Primary outcome for each job is the paired ratio of **total CPU time
with the original review to total CPU time with batched review**, both
using the same installed Rastropy solver. Also report the effect of
batching with stock Astropy, the solver change with each fixed review
method, and both changes together. Only the two fixed-review solver
comparisons measure a drop-in library change.

Use [paired whole-round resampling](../record_checks.py) for every
contrast, 10,000 draws, seed 3812026, linear 2.5th and 97.5th
percentiles of the median paired ratio and difference. Report median
arm times separately. Withhold a speedup if either primary-to-repeat
interval for that contrast and clock extends outside 0.95 to 1.05.
Call a stable comparison faster for ratio above 1.05 and lower bound
above 1, slower for ratio below 0.95 and upper bound below 1. Otherwise
call it inconclusive. The intervals describe runner variability. They
do not measure uncertainty about the incidence of flares.

[Selection and numerical limits](PARITY.md) ·
[Host sample and data credit](../infrared_survey/METHOD.md) ·
[Paired sample and data credit](../infrared_controls/METHOD.md)
