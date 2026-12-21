# Could we flag a WISE flare on its first observed visit?

The [previous search](../infrared_alerts/README.md) used every visit to
find the baseline and then chose a peak. Some measurements came years
after that peak. Here we treat each new **completed visit** as a
decision point. We ask what a researcher could have known from the
earlier measurements of that source.

This comparison is exploratory. We have seen the unaltered and
simulated full-series results, including the [exposure splits](../wise_split/README.md).
This plan precedes running either method below on the archived sample.
The alert policies are ours. The inputs, conversion, quality choices,
[references and data credit](../infrared_controls/METHOD.md#data-credit)
are the same as in our paired study.

## Freeze the inputs

Use the [prepared visit archive](../infrared_controls/evidence/stock/replay.json.xz)
for all 582 catalog hosts and their 582 neighboring field sources.
Keep all 10,723 visits, their fluxes, individual standard errors and
dates in both bands. Retain sources with zero or few observations
in every population denominator. Field sources have unknown variability.

This is a replay **conditional on the prepared observation streams**.
Selection, associations and visit grouping used the archive. We do
not simulate when individual exposures were available, or when a visit
could have been declared complete. The alert rule must not use a
future visit, the current measurement to set its own baseline, or a
catalog date to trigger an alert. A flare host was selected from WISE
data, so matching a date is a consistency check on a selected sample.

## What each decision uses

For visit `j`, require two or more earlier visits from the same source.
In each band compare these two baselines on the first `j` visits,
excluding the current one. Start numbering at zero.

* **All earlier visits**. Use a single block covering the entire
  history, with equal weight for each point. This is also the answer
  if the segmenter returns only one block.
* **Bayesian Blocks**. Fit only that history, independently per band,
  with `fitness="measures"`, the individual errors and the
  [visit prior](../../../examples/neowise_blocks.py)
  `ncp_prior=1.32+0.577 log10(j)`. Recompute each fit because the
  penalty changes with the length. Use the [original faint-block
  rule](../../../examples/infrared_search.py), starting at the
  lowest-mean block and stopping at the first five-sigma excess.
  Do not apply a full-curve variability screen.

Let `m` be the selected visits' mean flux, `s` their population
standard deviation and `e` the propagated standard error of that
mean. In each band require the new flux `y` with error `u` to satisfy
`y - m > 5 max(s, hypot(e, u))` in binary64. An alert requires
both bands at this same visit. Report all alerts, even if a source
has been flagged before. Do not remove any earlier measurement from
future fits based on an alert. Keep the original source and visit
order, including instants with no decision.

## What we will count

For both policies, count alerted visits, alerted sources and sources
whose **first** alert falls within 90 days of the reference date
(inclusive). Count sources with any such alert separately. Use the
paired host's date for its field source. Report any earlier alert
that prevented a lifetime-first date match, and when the two
baselines disagree. Compare the two policies on the same histories.
Each candidate on a field source adds review work. Its origin is unknown.

The primary injection is a 90-day rectangular pulse that adds half
the source's unmodified median visit flux to each band. Use the same
[seven durations](../infrared_cadence/windows.py) and
[seven amplitudes](../infrared_alerts/search.py), including the W1-only
and W2-only controls. Apply these to the **582 field sources**.
The median over the full source only sets the simulated amplitude.
The detector never receives it. Leave all errors unchanged.

Use uniformly distributed start dates for a pulse wholly inside
MJD [55200, 59945]. The pulse includes its start and excludes its end.
Count a recovery only if the **first affected visit** has two earlier
observations, triggers a two-band alert and did not already trigger
one without injection under the same rule. Earlier alerts on unrelated
dates do not disqualify this visit. Later detections cannot rescue a
first-visit miss. Report all-start and eligible-start fractions as
ratios of summed calendar lengths. Show losses to no visit and to
insufficient earlier history separately. These rates are distinct
from the retrospective recovery rates.

The primary contrast is the change in all-start recovery in percentage
points from using Bayesian Blocks instead of all previous visits.
Also report retained, gained, lost and missed fractions and the change
in alerted field sources. Use 10,000 paired resamples with replacement
of all 582 source positions, one call to
`np.random.default_rng(8132026).integers(0,582,size=(10000,582))`,
linear 2.5th and 97.5th percentiles. Reuse that draw matrix across
comparisons. Keep exact integer lengths through aggregation. No
independence assumption across visits, simulated pulses or the two
fits on a source. Intervals describe the observed source mix and do
not account for matching uncertainty, selection or spatial dependence.

## Why simulated starts need no extra fits

If the first affected visit is `j`, all earlier measurements equal
the observations. The input to the fitter, the penalty and the
baseline therefore equal those at visit `j` without the pulse.
For a duration `D` and date `t[j]`, the corresponding starts occupy

`(max(55200, t[j] − D, t[j−1]), min(t[j], 59945 − D)]`.

Omit the previous date at the first visit and clip empty intervals
to length zero. Boundary points of the overall continuous distribution
have zero weight. On this range a binary64 MJD is an integer multiple
of 2⁻³⁷ day. Compute every length in those units. Verify them with
an independent sweep over all pulse entry and exit times and compare
direct injected fits on constructed histories. Multiple affected visits
still count only once. This argument stops at the first affected visit.

## Agreement and cost

Require identical results on the same machine from Astropy and both
the direct and scoped Rastropy calls. Check the chronological input
slices, prior, edge shape, dtype and bytes, baseline statistics,
decisions on every visit, output order and CSV bytes. Record the actual
routes, warnings, array changes and restoration of bindings. Exercise
short histories, ties, exact cutoffs, changes to the present and
future, gaps and failures separately. The time-series bounds and
[solver assumptions](../variability/PROOF.md) still apply. Agreement
on the archive is empirical.

Use the [timing plan](TIMING.md) to compare both ways of calling
Rastropy with Astropy. Keep the single-block baseline as a separate
scientific choice. A faster detector with different inputs or
decisions cannot count as an implementation speedup.
