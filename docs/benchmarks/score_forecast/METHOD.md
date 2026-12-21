# Do the fitted windows predict a dip on later dates?

The [comparison on known binaries](../bls_objective/KNOWN.md) gained one
first-peak period match with depth signal-to-noise. The initial screen
would have removed that star. Matching a period is only one question.
Does the fitted eclipse interval still select fainter measurements years
later, without adjusting the time, duration or period?

## Scope and timing

This is an exploratory follow-up. We know the unweighted results, the
published periods and the results of the [2020–23 frequency study](../bls_resolution/REPORT.md)
and [2024–25 local fits](../eclipse_update/REPORT.md). The
[weighted comparison](../weighted_bls/METHOD.md) is in progress.
This plan precedes evaluating the four sets of first peaks on the
combined later dates. Do not treat these observations as a fresh
confirmatory sample. We reuse the data and some predictions. We make
no timing comparison between objectives or between weighting choices.

## Four solutions per binary

Use each of the 33 original stars, including the three outside the
nominal period range and those that fail the initial screen or later
cuts. Keep the original 20,879 discovery observations and the original
frequency grid. Take the recorded first global maximum, using the
short band first on a tie and the first index within a band.

| Astropy objective | Photometry | Fit source |
|---|---|---|
| `likelihood` | Equal weights | [Original full search](../keller_sample/README.md) |
| `snr` | Equal weights | [SNR search](../bls_objective/README.md) |
| `likelihood` | Per-observation errors | [Weighted search](../weighted_bls/METHOD.md) |
| `snr` | Per-observation errors | [Weighted search](../weighted_bls/METHOD.md) |

Use the **same** period, duration and center as in the corresponding
Astropy comparison. Require the same target order, observation and
trial hashes, labels and time origin for all four solutions. Keep
the first maximum even when a later equal peak would be closer to
the published period. No refit, scaling of the period, alignment of
eclipses, or new labels. Measurements of later brightness play no
role in picking a solution.

## Later measurements

Use the [existing extracts and selection](../eclipse_update/sample.py)
from the same [ZTF and IRSA archives](../keller_sample/METHOD.md#data-credit).
Verify hashes and disjoint observation IDs for each source. Use all
36,017 detections from 58849 ≤ MJD < 60310 and all 9,656 available from
60310 ≤ MJD < 61041. Require a total of 45,673. Concatenate the two
windows per star in chronological order, shift each filter median to
the r median once on this combined set, and subtract the first discovery
HJD from every later HJD. Keep the later measurements unweighted for
all four evaluations. Pooling the dates increases the number of sampled
cycles. It can also expose changes in calibration or timing.

## Descriptive contrast

For each star and solution, use Astropy's `transit_mask` on the
combined dates. Count each pair of one in-window and one out-of-window
brightness measurement. Give +1 if the in-window magnitude is larger
(fainter), −1 if smaller and zero for equality. Divide the sum by the
number of pairs. A contrast of 1 means every in-window observation was
fainter. Verify the integer sum both from direct pair counts and from
[centered ranks](../eclipse_selection/phases.py). Retain exact rational
values for comparing solutions. If either group has fewer than five
observations, or the window is invalid, assign zero to the all-star
mean, mark coverage explicitly and show counts.

The main descriptive comparison is the change in mean contrast across
the 33 positions from equal-weight likelihood to equal-weight SNR.
Also show that change with reported errors and the effect of using
errors for each fixed objective. Report how many contrasts rose,
stayed equal or fell, including unchanged fits. Count changed masks
independently for discovery and later dates. Report all systems and
show the already identified J1513+7037 individually. This sample
does not estimate detection rates among unlabeled stars.

## Phase diagnostic

Use the [same rotation calculation](../bls_resolution/METHOD.md#outcomes).
Require a valid duration strictly between zero and the period, at
least five observations on each side, a positive contrast and a
one-sided phase fraction at most **1/2,640**. This is 0.05 divided
by 33 stars and four solutions. Keep the full denominator of 132,
even if windows coincide. Recompute this decision exactly using the
integer numerator and circumference. The original studies' cutoffs
apply only to their own results.

Check the [best attainable fraction](../PHASE.md) on the actual
dates for all valid windows. Cross-check the independent allowed
phase intersection with the sweep on ideally separated magnitudes.
Show the number of windows with too little coverage, those unable
to pass on timing grounds, the remainder and actual passes. Report
any change to the count due to the initial screen and the post-search
cuts separately. A non-passing prediction cannot exclude a genuine
eclipse. This diagnostic assumes uniform relative phase. Detection
limits, nonuniform cadence, timing evolution, aliases, correlated
photometry and reusing the data limit interpretation. The four
solutions for one binary are paired.
