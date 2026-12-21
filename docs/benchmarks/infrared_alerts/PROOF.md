# What can one WISE visit establish?

## Calendar identity

Hold the input visit times fixed, strictly increasing in each source.
Let the calendar be `(L,H]` with `L = 55200` and `H = 59945 − D`.
An increase of duration `D` starting at `s` contains visit `k` if
`t[k] − D < s ≤ t[k]`. It contains only that visit if it also excludes
the two neighbors. Monotonicity then excludes every other visit.
Intersecting these constraints gives

```text
left  = max(L, t[k] − D, t[k−1])
right = min(H, t[k],     t[k+1] − D)
length = max(0, right − left)
```

Omit the neighbor bound at either end when the neighbor is missing.
The use of `(L,H]` assigns zero probability to the singleton `L`,
as does the continuous uniform law. Visiting exactly the left edge of a
pulse counts. A visit at its right edge is outside. The lengths for
different visits cannot overlap, so their sum cannot exceed `H − L`.
Exclude series with fewer than two visits to require an outside visit.

Every archived MJD lies in [32768, 65536). A binary64 day in that
interval is an integer multiple of 2⁻³⁷ day. Multiplication by 2³⁷
is exact. The integer bounds, date subtraction and cumulative lengths
in the [implementation](search.py) need no fractional rounding.
Even the total across 582 sources is below `582 × 4745 × 2³⁷ < 2⁵⁹`
ticks per duration and setting, within signed 64-bit range. Reporting
fractions and bootstrap percentiles uses floating-point arithmetic.
The [independent sweep](audit.py) partitions the calendar at every
visit and every `visit − D` and compares the individual lengths.

The injected flux depends only on the source, visit and setting. It
does not depend on the chosen start date or duration after membership
has been determined. With a deterministic fit and fixed timestamps,
errors and increments, one calculation per triple suffices. This
argument applies to rectangular pulses measured at visit times.
A varying signal within or between visits would need its own sampling
model. An unobserved event and an event with all visits inside both
receive zero credit here.

## Decisions and ties

When the old rule triggers, [the additional decision](../../../examples/wise_followup.py)
immediately returns no extra candidate. Otherwise no jointly high run
can have length two or more. Every remaining high coincidence is
isolated. Scanning those indices in ascending order with strict score
improvement retains the earliest maximum among finite scores.
The original and added lists are disjoint. The additional eligibility
intervals also exclude all the dates on which the
[earlier recovery definition](../infrared_cadence/METHOD.md#what-counts-as-a-recovery)
could earn credit. No independence assumption is needed to add their
probabilities under the same start distribution.

An additive calibration shift and a physical pulse that supply
identical W1 and W2 visit arrays, times and uncertainties to this
detector have identical predictions. A single alert by itself cannot
distinguish those causes. Reference-date coincidence and selection
on related data do not establish a true event or a false alarm.

## What remains empirical

The [audit](audit.py) checks every underlying time, injected value,
unmodified error, two-visit decision, index, tie rule and calendar
credit. It evaluates the single-visit decision independently from the
two high masks, compares the older observed-run archive, and uses a
[separate detector check](../infrared_survey/audit.py). All output
edge bytes, baseline states, predictions, alert scores, calendar
weights and totals must agree for every accepted run.

This does not establish numerical equivalence on every possible input.
The [Gaussian fitness argument](../gaussian_pruning/PROOF.md) has
its own conditions. Hash comparisons assume integrity of the records,
software and hardware. Unknown field variability, the choice of prior
and baseline, within-visit variation, correlated noise, blending,
completeness outside this sample and time to a real alert remain
unresolved.
