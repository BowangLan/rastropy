# Can an observer review fewer WISE alerts without missing the peak?

The [visit replay](../wise_history/README.md) found 1,180 alerts on
236 of 582 flare hosts with Bayesian Blocks. Reviewing every alert
gave 203 sources with a report near the catalog date. Reviewing just
the first per host gave 82. We have seen those results, including the
individual decisions and the [first-visit simulations](../wise_history/METHOD.md).
Here we fix two intermediate policies before computing their outcomes.
This is an exploratory analysis of review workload. No new sources
or independent discovery labels enter this comparison.

## Freeze the decisions, vary what reaches the observer

Use every original history and every two-band flag from
[the 8,989 decisions](../wise_history/record.json). Use the same
sources, [data and credit](../infrared_controls/METHOD.md#data-credit),
ordering and visit grouping. A flag requires a positive excess over
the earlier baseline in **both** bands, according to the earlier rule.
Preserve both baselines, Bayesian Blocks and a single group containing
all previous visits, with the same two earlier visits required. Never
remove a measurement from a fit because of a review decision.

An episode is a consecutive run of flags for this source. An
unflagged visit ends the episode. A gap in time, regardless of its
length, does not end it. This deliberately counts runs of observed
flags. It makes no claim about whether a source stayed bright in a
gap. In particular, a new physical flare could arrive during a gap.

Compare four reporting policies on exactly the same flags.

1. **Every flag** sends an update at every flagged visit.
2. **First per source** sends only the first flag, even if a later
   episode begins. Keep this state for the entire replay.
3. **Episode start** sends the first flag after an unflagged visit
   or the first flag for a source.
4. **Start and rise** also sends a later flag in the same episode
   if **both** bands have brightened by more than five times their
   combined error since the most recent report from this policy.
   For each band test `new - sent > 5 * math.hypot(err_new, err_sent)`.
   Use binary64, a strict inequality and the previous reported visit,
   even when there were intermediate flags. Success updates the
   comparison point. A failed test leaves that point unchanged.
   This threshold reuses the numerical scale of the alert rule. It
   is an operational choice without a calibrated false-alarm rate.

All policies act online given the prepared visits and their flags.
A policy has access to neither catalog dates nor future visits. No
smoothing or later confirmation changes a past decision.

## Primary comparison

For the **582 catalog hosts with Bayesian Blocks**, compare **start
and rise** to **every flag**. Report the number of reviews saved
(one per suppressed alert) and the number of hosts losing all
reports within 90 days of their catalog date, endpoints included.
There can be no gains over every flag because every report requires
a flag. Also report how many matches are restored by allowing rises
compared with episode starts alone. Show both counts separately,
without imposing a price per missed date match.

For each baseline, report all four policies on the same 582 hosts
and 582 neighboring sources. Include empty histories. Count reports,
sources with a report, repeats after a source’s first report,
reports near the date and sources with a report near the date. Use
the paired host’s date for a neighbor. Neighbors have unknown intrinsic
variability. They are controls for review workload. This catalog was
selected from related photometry, so the date comparison is a
consistency check. It cannot estimate survey completeness.

## What about a newly arriving signal?

Repeat the [simulated first-visit question](../wise_history/METHOD.md#why-simulated-starts-need-no-extra-fits)
on all 582 field sources at all seven durations and seven amplitudes.
Focus on the same **90-day, +50%** pulse in both bands. Retain the
same credit rule. The first affected visit must have two earlier
visits and must newly cross the two-band flag threshold. A visit
that already triggered a flag cannot earn credit, even if the
simulated rise could produce a new report. Require a report **at
that visit** as well. Keep unobserved pulses and insufficient histories
in the denominator of possible start times. State the corresponding
results among starts with enough earlier visits separately.

For a given first affected visit all earlier flags and reports are
unchanged, as are the earlier fits. The reporting state by induction
therefore equals that immediately before this visit in the original
stream. Evaluate the rule with the modified flux and that stored
state. The amplitude is fixed per source by the earlier study. The
result is constant on the same start intervals. Sum their lengths
in units of 2⁻³⁷ day. This argument ends at the first affected visit.
It cannot answer whether a later visit would trigger follow-up.

## Verification and uncertainty

* Compare the streaming rule to a separate reconstruction of
  consecutive runs and first reports. Check the reported flux and
  both contributing errors for each rise, absence of an intervening
  qualifying rise and reset boundaries. For each source require
  nested report sets in the order first, start, start and rise,
  every. Require identical first reports. Check unchanged state for
  simulated branches. Compare every-flag totals and first-report
  dates against the published observations. Reproduce all earlier
  injection totals before interpreting the restricted counts.
* Use the same [paired resamples](../wise_history/analysis.py) of
  582 source positions with replacement, seed 8132026, 10,000 draws
  shared across comparisons. For the two primary counts use the
  linear 2.5th and 97.5th percentiles of the paired differences
  summed over sources. For new reports in the main pulse scenario
  use percentage points, with integer lengths aggregated before
  division. These intervals describe the mix of the archived sources.
  They omit spatial dependence and uncertainty about selection.
* Separate changes of policy from changes of implementation.
  Replay the stored visits with Astropy and Rastropy using
  the same baseline. Compare every fit, every flag and the resulting
  report sets. Do not infer a timing gain from suppressing reviews.
  [Search times for the original flags](../wise_history/REPORT.md)
  exclude this additional decision.
