# Does a WISE review alert survive splitting the exposures?

The [single-visit review](../infrared_alerts/README.md) added 16
hosts, 15 close to the published dates. This motivates a follow-up.
We know those full-data results. We set the rules here before computing
any split decisions. This is a robustness check after selection.
Every exposure in a split was already available for the selection.

## Data and visit membership

Use [the same observations and credits](../infrared_controls/METHOD.md#data-credit)
for 582 hosts and 582 nearby field sources. Keep empty sources.
Keep the [original quality and association rules](../../../examples/infrared_search.py)
and form the original visits once. Label visits by their zero-based
position in that source's original light curve. Preserve labels
when short visits disappear or a median date changes.

Reproduce the unsplit candidate list on the original visits. Also
repeat the fit on **all** accepted exposures in visits with at least
six exposures. This second full-data comparison isolates the effect
of requiring enough measurements for two groups of at least three.
Both sides use this same set of visits. An original review with too
few exposures at its target, or fewer than two retained visits, stays
in the primary denominator as unavailable.

## Splits

Order accepted exposures within each retained visit by observation
time. Keep W1, W2 and their errors from an exposure together.

1. **Alternating** is primary. Assign the first, third and subsequent
   odd positions to A, and even positions to B.
2. **Earlier and later** checks whether time ordering matters. Give
   the first half (rounded up) to A and the rest to B.
3. **32 random splits** assess sensitivity to assignments. Use
   `numpy.random.default_rng([20261221, k])` for `k = 0, …, 31`.
   Visit sources and retained visits in the original order, hosts
   then fields. Permute the indices in each visit and give A the first
   half rounded up. Sort each half back into observation time order.
   Use separate streams per repetition. The splits reuse data, so do
   not treat them as independent discoveries.

For each half recompute the visit times, fluxes and errors from its
own exposures using the original median, propagated uncertainty and
median absolute deviation rule. Fix original visit boundaries even
if deleting measurements would create a gap. No exposures move
between visits. Repeat fitting, baselines, thresholds, the variability
diagnostic, joint runs and single-visit ranking on each side from
scratch. Use exactly the [two-list rule](../infrared_alerts/METHOD.md).
Never provide reference dates to the detector.

## Outcomes

The primary result is the **count among all 16** additional hosts
where A and B **both select a single-visit review at the same
original visit** in the alternating split. Also give it among the
available hosts and separately among the 15 previous date matches.
A two-visit run, a review pointing elsewhere, no alert, or insufficient
data earns no credit. Report how often the target visit is jointly
high on both sides regardless of ranking. Report the restricted
full-data result, then give the earlier/later and random-split results
on the same targets. For the latter report the distribution across
splits and the number of successes per host.

For **all** host and field sources, count how many fit on both sides,
how many produce a review on either or both sides, how often the
same visit wins both reviews, and how many of these are new relative
to the original review at that location. Include reviews that replace
an original run in this accounting. Compare full-data and split
results on the same retained visits. Report both samples separately.
Do not use absence of a field alert to estimate population purity.

Disjoint exposures can share calibration, a sky background, seasonal
effects or confusion with a neighbor. Smaller groups also increase
uncertainty. Agreement does not confirm an astrophysical event, and
disagreement does not show that an alert was spurious.

## Verification

Use fixed inputs for each comparison. Record the mapping from rows
to visits and check that each split is an exhaustive disjoint
partition. Compare fresh photometry with an independent scalar
calculation (relative tolerance 1e−12, exact visit times). Preserve
enough information to reconstruct the actual inputs on CPUs with
different magnitude conversions. The unmodified observation check
requires identical visit identities, dates, original run and review
choices. Report differences in scores.

Compare every fit with stock Astropy 7.2.4 and the public Rust
preview on one Linux x86-64 installation. Require the same edge
bytes, high masks, variability flags, scores, candidate dates and
review indices within each comparison. Record native dispatch and
preserve the outcomes. This study does not time the solvers.
