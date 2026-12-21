# How often does a two-band flare search flag matched field sources?

The [first experiment](../infrared_survey/README.md) looked at **823
published flare hosts**. A shuffle of those same measurements can
retain actual flare flux. It cannot tell us what the detector would
flag in a different object. Here we ask how many other sources would
require inspection and whether the same program recovers short
artificial events on their actual noise and visit patterns.

This plan precedes downloading comparison light curves or running
the detector on any of them. We have seen the earlier host results,
read the catalog schema and tested a three-arcminute position query
around the first two published hosts. We use the same analysis for
each object, including all failures to obtain a usable fit.

## Identity and matching

[Necker et al., section 2.1](https://www.aanda.org/articles/aa/pdf/2025/03/aa51340-24.pdf#page=3)
used NEWS and two other catalogs to assemble a parent population.
Use [Khramtsov et al. (2020)](https://www.aanda.org/articles/aa/pdf/2020/12/aa34122-18.pdf)
[NEWS](https://doi.org/10.26093/cds/vizier.36440069) for comparison
sources. The word “control” here means another catalog position with
**unknown** variability. Even a true astrophysical flare can occur in
a control. A flag rate here is a measure of inspection work.

1. Keep all 823 rows of the [corrected host list](../infrared_survey/hosts.csv)
   in the selection accounting. Of these, 676 have a bare AllWISE
   name of the form `Jhhmmss.ss±ddmmss.s`. Query NEWS within 10 arcmin
   of those 676 positions via VizieR. Require exactly one NEWS
   counterpart of the same name within two arcseconds.
2. Require `xgalProb ≥ 0.90` and finite W1 and W2 magnitudes with
   positive errors for both members. Match on catalog values only.
   There is no requirement on subsequent light-curve coverage, measured
   variability or success of the search. Keep the published sky position
   for the original query and use the comparison's NEWS coordinates,
   rounded to five decimal degrees, for the new one.
3. Candidates must lie between 30 and 600 arcsec, inclusive, from the
   host. Exclude all 823 catalog names, stripping any `WISEA ` prefix,
   and anything within 10 arcsec of any of those hosts. Exclude
   duplicate NEWS AllWISE identities in a field. Use great-circle
   separations between the tabulated coordinates, rounded to the nearest
   microarcsecond. Each comparison name can be used at most once.
4. Allow differences up to 0.5 mag in W1 and W2 separately, 0.2 mag
   in W1 − W2 and a factor 1.5 in each band’s magnitude error. Rank
   by the following integer cost in millimagnitudes. Use the catalog
   precision directly, with no fitting, floating-point log or rescaling.
   For differences `a,b` in W1 and W2, and `c,d` in their errors, use

   ```text
   a² + b² + 4 (a − b)² + 25 (c² + d²)
   ```

5. Process the original hosts in increasing parent ID. Take the
   lowest cost still available, then smallest angular separation,
   then lexicographically smallest AllWISE ID, then PS1 ID. No swaps,
   extra objects, rematches, or attempts to make the final outcomes
   more similar. The assigned integer key for a comparison is the
   host's parent ID plus 100,000,000. It is a local row identifier.
   Record all exclusions, counts and the matching variables.

The match targets survey depth, approximate coverage and sensitivity
through proximity, brightness, color and error. Actual cadence,
correlated noise, redshift and object type can still differ. Report
the final numbers of visits and clean exposures per member and paired
differences, before drawing conclusions about the observed leads.

## Original observations

Use the same [public WISE and NEOWISE releases, cone and columns](../infrared_survey/METHOD.md#published-inputs-and-scope)
for controls, including all flags and missing measurements. Preserve
the historical exposures for hosts. The [program](../../../examples/infrared_search.py)
reads a combined local FITS table, selects exposures before MJD 59945,
stacks visits and fits both bands independently with Astropy's
`fitness="measures"` and `ncp_prior=1.32+0.577 log10(N)`, where `N`
counts **visits**. Keep the original baseline and joint run rules.
A lead requires at least two consecutive bright visits in both bands.
We do not filter on the preliminary variability statistic.

**Primary outcome.** Count all leads in the unaltered matched controls
divided by **all matches**, including missing and too-short series.
Show the same fraction for the matched hosts, the four paired outcomes
and the difference in percentage points (hosts minus controls). For
both fractions and the difference, use paired 2.5th and 97.5th
percentiles from 10,000 resamples of the pairs in parent ID order,
NumPy `default_rng(4112026)` and a single `(10000, n)` array of integers
from 0 to `n−1` with linear interpolation. Also report the two-sided
95% Wilson score interval for the control fraction, using
`z = 1.959963984540054`, to show uncertainty if very few are flagged.
Use these descriptive intervals conditional on the matched set.
Spatial correlations and selection are outside that uncertainty model.

Show the number of matched hosts whose estimated peak lies within 90
days of the catalog date. For controls separately count coincidences
with the paired host's date. Shared observing windows can affect that
count. Include both signed and absolute differences in visit counts
and the number of pairs with both sets of fits. Distinguish genuine
unknown controls from simulations and from published hosts.

## Injections on the comparison light curves

Use two preassigned amplitudes of **four and eight times** the median
visit error in each band. Add that band’s constant increment to two
consecutive interior visits, leaving the time, error and all other
observations unchanged. For `N ≥ 4` draw the first index uniformly
using `default_rng([4122026, parent_id]).integers(1, N-2)` with the
original host ID and zero-based indexing. Use the same index for both
amplitudes. Do this after stacking and before fitting. Keep every original
control including those already flagged. If `N < 4` record no injection
and no recovery. No events are placed in gaps.

A hit requires a selected joint bright run whose visit indices overlap
the two injected visits by at least half their union. Count hits out
of all matches and out of attempted injections. Also give the count
of newly recovered events where the original curve did not already
have a matching run. Reuse the paired draws above for rates out of
all matches. Report separate counts for 0–3, 4–8, 9–15 and 16+ visits.
The current flagger can still choose a different high interval over the
injected event. Noise, intrinsic variation and gaps stay in the data.
These are simulated increments at known visits. This model does not
propagate changes in photon statistics or model a physical flare.

## Precision and cost

Compare stock Astropy 7.2.4 with the direct `rastropy.stats.bayesian_blocks`
function from the [public CPython 3.12 Linux x86-64 wheel](../../releases/preview-20261221-b6811fd/SHA256SUMS).
Use CPython 3.12.16, NumPy 2.5.5, the same machine and one logical
CPU. Require exact same-host input and output fingerprints for each
preparation stage, all returned edges including dtype, both baselines,
selections, final CSVs, visit membership and injection results. Check
warnings, mutations, native counts, and loaded binaries independently.
Keep discrepancies visible. Do not transfer bit-level guarantees across
platforms. [Magnitude conversion](../infrared_survey/README.md#why-can-a-replay-differ-on-another-computer)
can change low bits even in unmodified Astropy.

Measure the complete local FITS-to-CSV job on the unmodified matched
pairs. Follow the [previous paired timing rules](../astropy8_cost/METHOD.md#timing-and-reporting)
for the infrared job. Use the same order of four arms, fresh processes,
one warm-up round, eight measured rounds and full verification. Use
the direct function for both Rust arms. Time
file read through write and the fitting stage separately. Include
launching the fits, exclude interpreter startup, imports, verification,
archive downloads, conversion to FITS, label scoring and injections.
Compare medians of the within-round ratios on a single host. Use
[the same function](../record_checks.py) with seed 3802026, 10,000
paired round resamples and linear 95% intervals. CPU is primary.
Report elapsed time separately. Withhold a speed claim unless both
repeat intervals fall within 0.95 to 1.05 and the effect interval
clears parity with a median above 1.05. Keep absolute times, memory
and intervals even if that test fails. No retries of measured rounds.

An agreement here is an empirical check for the sampled measurements.
It cannot establish completeness, contamination in the published
catalog, the number of distinct astrophysical events or a population
false-positive rate. The comparison asks what the unchanged program
would send to a reviewer.

## Data credit

This work uses the VizieR catalog service at CDS, Strasbourg, France,
and the Northern Extragalactic WISE × Pan-STARRS catalog by Khramtsov
et al. (2020). The [original data credits](../infrared_survey/METHOD.md#data-credit)
apply to the Flaires catalog, IRSA, WISE and NEOWISE.
