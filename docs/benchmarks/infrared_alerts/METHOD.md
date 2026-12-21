# What would we gain by reviewing a single bright WISE visit?

A short event can have only one recorded visit. The
[calendar experiment](../infrared_cadence/README.md) found that
30- and 90-day pulses had zero dates with two brightening visits
and an outside visit in these data. That result depends on both
the observations and the evaluation rule. We also know the
[two-visit results for the original matched pairs](../infrared_controls/README.md).

[Necker et al. (2025), section 2.3](https://arxiv.org/pdf/2407.01039#page=4)
use evidence from more than one measurement in an excess, as well
as baseline, coincidence, gap and other cuts. We use the same
independent, simplified detector as our two earlier experiments.
This study compares two retrospective review policies. It cannot
measure the completeness of Flaires, identify physical events,
or determine whether an alert could be issued in real time.

We fixed the choices below before measuring the additional alerts
or the single-visit injections. Use the
[same 582 pairs, inputs and credits](../infrared_controls/METHOD.md)
and the [fixed visit archive](../infrared_controls/evidence/stock/replay.json.xz).
Keep sources with no observations, incomplete histories or too few
visits for a fit. The field sources are nearby objects with unknown
variability. They do not form a sample of verified nonvariables.

## Change only the decision after fitting

Apply [the same search](../../../examples/infrared_search.py).
A visit consists of at least three accepted exposures. For sources
with at least two visits, keep the two separate Gaussian Bayesian
Blocks segmentations, the visit-count prior, the faint-block baseline,
the five-sigma threshold, and the W1 and W2 high masks. Keep the
variability score as a diagnostic. Do not cut on it.

1. **Two visits.** Keep the original winning run of at least two
   consecutive jointly high visits. Runs are scored by the sum of
   the two standardized peak excesses, with the first run winning a tie.
2. **Add single visits to the review list.** Keep every two-visit
   candidate and its original peak unchanged. Only if there was no
   such candidate, consider isolated visits high in both bands.
   Rank them with the same score formula evaluated at that one
   visit, including the baseline error and scatter in each band.
   Keep the first maximum. Return at most one candidate per source.

Count the added alerts among all 582 unaltered hosts, all 582
unaltered fields, and those in each group with enough visits to fit.
Count host peaks within 90 days inclusive of their reference dates
and field coincidences with the paired host date. Look up dates
only after selecting alerts. Report absolute counts, fractions,
and the number of extra field alerts per 1,000 field sources.
A field alert is a review cost. Its truth is unknown.

## The extra recovery when only one visit samples a pulse

Use the [same uniform calendar](../infrared_cadence/METHOD.md).
Keep the times, errors, gaps and exposure counts fixed and treat the
observed fluxes as the background, including any real variability.
The start is uniform from MJD 55200 through 59945 minus the duration.
A rectangular increase applies for `start ≤ t < start + duration`
at visit times. Only the field half receives injections.

**Primary outcome.** For a 90-day pulse adding 50% of each band's
median observed flux, measure the proportion of **all start dates
on all 582 sources**, with equal weight per source, on which

* exactly one visit is in the pulse and at least one other visit
  supplies possible baseline information,
* the original two-visit detector finds no qualifying run on the
  injected series, and the extra alert is at that injected visit,
* the same single-visit alert was absent at that date before
  injection.

Also give the proportion conditional on the first condition and
the count without the third condition. Identify pre-existing
alerts separately. The policy may leave a source with a two-visit
run pointing elsewhere. Such a case is a miss even if the injected
visit was bright.

Repeat for 30, 90, 180, 270, 365, 540 and 730 days with each of
25%, 50% and 100% of the original median flux and four and eight
times the original median visit error per band. This measures the
additional fraction from exactly one sampled visit. Do not count
or infer gains on pulses with more than one sampled visit. Retain
the original two-visit recovery definition and
[published fractions](../infrared_cadence/rates.csv) for comparison.
The two credits are disjoint by construction.

As negative controls, also add 50% of the median flux to just W1,
then to just W2. Report how often the other band already supports a
new coincident alert at the injection. These controls test rejection of
a one-band change on the measured backgrounds. An instrumental change
in both bands with exactly the same measured values as a flare would
be observationally indistinguishable in this experiment.

Integrate exactly over dates using the integer units in
[the original partition](../infrared_cadence/windows.py). For every
visit intersect the start intervals that contain it and exclude its
neighbors. Exclude curves with fewer than two visits. Check each
weight against a separate sweep over all boundaries. Fit each
available single visit once per setting, even at zero calendar weight.
Count outcomes by source before resampling.

Use one array of 10,000 paired resamples of all 582 sources from
`np.random.default_rng(7432026).integers(0,582,(10000,582))`.
Use linear 2.5th and 97.5th percentiles for the primary unconditional
fraction, eligibility and extra alert fractions. Report a Wilson
interval with `z=1.959963984540054` for the field alert fraction.
These intervals describe variation in this set. They omit selection
effects and dependence between nearby objects.

## Verify and measure the same work

Time the additional single-visit experiment, starting with prepared
visits. Build calendar weights, generate all seven changes at every
visit with an outside baseline, fit both bands, select both lists
and accumulate results. Include the unaltered hosts and fields.
Exclude reading the archive, checking answers, consulting catalog
dates, resampling and plotting. Give the fit-only time separately.

Use the [same release, controls and timing rules](../infrared_cadence/METHOD.md#computational-comparison)
as the calendar study. Use one logical CPU, Astropy 7.2.4, the
public full preview built from `c4cadf2`, separate stock and direct
import processes, one warm-up per arm and eight balanced rounds with
two copies per implementation. Require the same inputs, edge bytes,
baseline states, masks, chosen intervals, scores, and calendar
outcomes. Count dispatch independently, preserve every launch and
failure, and do not retry timing rounds. Report both clocks and peak
memory. Use CPU as primary. Withhold a speed claim if the repeat
checks or the pre-existing improvement threshold fail.
