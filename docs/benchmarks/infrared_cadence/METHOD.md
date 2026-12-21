# Would WISE have been looking when a flare occurred?

The [matched field experiment](../infrared_controls/README.md) put
an artificial increase on two existing visits. A real start time
can land in a gap. [Necker et al. (2025), section on effective sampling time](https://inspirehep.net/files/b21b8512023ca01d4c4ecff78b661265)
discuss the loss of observing time near breaks and the survey ends.
Here we measure how much of the calendar our simpler two-band search
could use. This is an injection experiment with a fixed sample. It
cannot measure completeness of the published catalog or the rate of
astrophysical flares.

We have seen the matched experiment and its two-visit results. Fix
the following choices before computing any of the calendar outcomes.
Keep the same comparison sample, cuts, timestamps, fitting algorithm
and candidate selection. Do not adjust the threshold to improve a
recovery count.

## One start date per source, integrated over the calendar

Keep all **582 NEWS field sources** paired to the known hosts.
Use the [published visits](../infrared_controls/evidence/stock/replay.json.xz)
from the original unaltered comparison, including empty light curves.
Use only the field half. Neither the host flare dates nor the control
detection results select start times. The true variability of these
sources is unknown.

For each source choose a start uniformly on the continuous interval
from **MJD 55200 through 59945 − D**. This common survey window
keeps the entire event inside the interval. Keep the long break,
seasonal gaps and the times before the first usable visit and after
the last. Do not wrap around or condition on the object's first
measurement. For a duration `D` of **30, 90, 180, 270, 365, 540
or 730 days**, brighten visits satisfying `start ≤ time < start + D`.

Apply the following constant increments independently to W1 and W2.
Use the original per-band medians over all retained visits.

- Add **25%, 50% or 100%** of that band's median flux.
- In separate trials add **four or eight times** its median visit
  error to connect to the earlier experiment.

Keep times, error bars, quality cuts and all other fluxes unchanged.
This rectangular pulse is defined on the stacked photometry. There
is no redshift correction, change in noise with brightness, modeling
of unrecorded exposures, or assumption of a particular dust response.

**Primary result.** Estimate the chance of a recovered event for
a 365-day pulse at +50% flux in a uniformly selected member of the
582, then compare it with 180 days at the same increment. Use a
paired difference in percentage points. Report all 35 settings,
including zeroes. Calendar eligibility and recovery given eligibility
are separate outcomes.

## What counts as a recovery?

1. Classify calendar time by the number of visits in the pulse.
   Keep zero and one separately. If at least two are inside, require
   at least one outside for a baseline. Only the remaining time is
   **eligible** under this evaluation rule. These categories exhaust
   the calendar. Report the number of sources without two visits
   for an original fit, without three for any eligible pulse, and
   with no eligible date at each duration.
2. For every eligible pattern run the existing [search](../../../examples/infrared_search.py)
   on both bands with [Astropy measured fitness](https://docs.astropy.org/en/stable/api/astropy.stats.bayesian_blocks.html),
   `ncp_prior = 1.32 + 0.577 log10(N)` for `N` visits. Retain its
   five-sigma baseline, joint bright runs, score and first-winner
   rule. Do not veto sources using the preliminary variability score.
3. Require the selected run to contain **at least two** injected
   observations and its overlap to cover **at least half the union**
   of the run and injected visit indices. All ineligible dates score
   zero. A different selected peak is a miss. Report separately the
   fractions with no joint run and with a run that fails the match.
   The calendar limit applies to this definition of recovery.

## Exact integration and uncertainty

Every visit changes membership only at `time − D` or `time`. Split
the start interval at those coordinates, aggregate the lengths for
each distinct contiguous set of visits, and evaluate each eligible
set once per amplitude. Reuse identical outcomes across durations.
No random date draws enter the point estimates. Treat binary64 dates
as exact, use integer ticks of 2⁻³⁷ day, and require each source's
lengths to add to the complete start interval. Check those lengths
against an independent intersection of allowed start times for every
nonempty visit slice and the complement for empty slices.

Report calendar fractions out of all 582 with equal source weights.
Conditional recovery is recovered time divided by eligible time,
pooled across the sources in question. Leave that ratio undefined
when the denominator is zero. Split by **0–3, 4–8, 9–15 and 16+
visits** as in the preceding comparison. Among sources with three
or more visits, split at the sample median of the larger of the two
band ratios of median error to median flux. Put equal values on
the lower-error side. Show visit counts in each group. Cadence and
errors can be correlated, so these are descriptive comparisons.

Use one shared set of 10,000 bootstrap resamples of 582 whole
sources with replacement using `np.random.default_rng(4282026)`.
Show linear 2.5 and 97.5 percentiles for overall eligibility,
unconditional recovery and the primary paired difference. These
resamples describe the spread from varying the sources in this sample.
Sampling designs, neighboring sky positions, systematics and uncertainty
in the detection process limit generalization. Avoid treating repeated
dates, bands, amplitudes or durations as independent sources.

## Computational comparison

Use the public CPython 3.12 Linux x86-64 build from
[the new preview source](https://github.com/BowangLan/rastropy/tree/c4cadf29df8933ca400925d7597bca636fa50e4f)
and the matching Astropy 7.2.4 installation. Require a verified
wheel, NumPy 2.5.5, one logical CPU and default numerical controls.
Use the same archived arrays on the same host. Measure generating
the calendar, creating the injected flux, fitting both bands for
every unique eligible slice at all five levels, selecting runs
and accumulating the exact outcomes. Also report the fitting part.
Exclude downloads, imports, archive decoding, input verification,
checking answers, resampling and plotting.

Use the [balanced four-arm order](../eclipse_grid/study.py) of
stock Astropy, a stock repeat, the direct Rastropy call and its
repeat. Use one warm-up and eight measured rounds in fresh processes.
Require byte agreement for inputs, edges, selected candidates,
injected memberships and all tallies. Check dispatch separately.
Report elapsed and process CPU time, peak memory, fitting counts
and delegated calls. Use CPU as the primary clock, the
[existing paired comparison](../record_checks.py) and 10,000
matched round resamples with seed 3802026. Require both repeat
intervals inside 0.95 to 1.05. A gain requires a median ratio
above 1.05 with a lower 95% endpoint above 1. Preserve unstably
timed results without a speed claim. No retries of measured rounds.

The primary scientific question remains answerable if the cost
comparison is inconclusive. See [data provenance and credits](../infrared_controls/METHOD.md#data-credit).
