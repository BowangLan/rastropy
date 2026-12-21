# Which BLS score recovers more eclipse periods?

## Motivation and timing of this plan

An earlier [unfiltered search](../eclipse_selection/REPORT.md) rejected 62 of
64 first peaks in unaltered observations because the best box was longer
than half a cycle. The same happened on 63 of 64 shuffles. The observation
motivated this **exploratory** follow-up. All likelihood outcomes, known
period labels and the earlier later-season checks are available to us.
We have used subsets of the 33 binary grids to develop an optimization
and check numerical agreement for the other score. This plan precedes
our full two-band searches with that score on both samples. We are
reusing the data and injections. The two sets of results are paired.

Astropy's [BoxLeastSquares.power](https://docs.astropy.org/en/stable/api/astropy.timeseries.BoxLeastSquares.html#astropy.timeseries.BoxLeastSquares.power)
offers two objectives. For a dip of positive depth `D` with `w` points
in the box and `r` outside, all with unit weights, the
[fast reference implementation](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/periodograms/bls/bls.c)
scores the window as follows in real arithmetic.

```text
likelihood     L = w D² / 2
snr            S = D / sqrt(1/w + 1/r)
               S² = 2 L r / (w + r)
```

The second score downweights boxes containing most observations,
all else equal. Count in the box and duration as a fraction of a
cycle can differ greatly under irregular sampling. Both phase **and**
duration are chosen by the objective at each period. Replacing the
power array with the returned depths divided by their errors could
miss different winners. Refit **every** period with `objective="snr"`.
Neither the ranking nor the real-number identity permits changing
Astropy's operation order. We preserve the default objective in
Rastropy. The scores do not share a scale.

The grid and cuts are motivated by [Keller et al. (2022), section 3](https://arxiv.org/pdf/2105.14028#page=3).
The authors describe Astropy BLS, their grid and their thresholds.
The objective comparison is our own. We do not assign an unstated
choice of objective to the published analysis. We make no inference
about all white dwarfs, the paper's completeness or whether observing
a different cadence would improve this sample.

## Hold the observations and search policy fixed

1. Use every target of the [known-binary study](../keller_sample/METHOD.md).
   Its 33 systems supply 20,879 discovery observations and 428,950,215
   periods per complete run. Retain all targets, including the three
   outside the nominal period range. Score the first global maximum
   against Keller's Table 1 for the 15 in-range systems first. Show the
   other known systems and the alternative labels separately using
   the earlier [published-period definitions](../keller_sample/scoring.py).
2. Repeat **all six** [Gaia candidate scenarios](../eclipse_selection/METHOD.md)
   at the same 64 positions. These are the unmodified observations,
   one within-filter shuffle per source, the same injections at 2, 4
   and 8 times each source's median magnitude error and the 4× hard
   limiting-magnitude check. Retain all 384 cases with no redraws.
   Keep the one previously ineligible curve as a failure for both
   scores. The other 383 cases have 4,731,207,631 periods per solver.
3. Require the same ordered observations, inputs and period grids as the
   recorded likelihood fits. Combine the original filters at their
   aligned medians. Use negated magnitudes and **unit weights**. Preserve
   fast method, oversampling of ten, both period intervals, increasing
   frequency, the original binary64 step and the 8 and 13 duration
   arrays. Select the highest **unrounded** score across both bands,
   taking the short band first on ties and first within-band index.
4. Do not restrict the fit to acceptable widths or choose a later peak
   when the winner fails. A candidate requires a fitted duration of at
   most half the period, at least five observations in the returned
   window, and a period more than 0.0005 days from both 0.02 and 0.1
   days. Record the original variability screen separately. Test all
   eligible positions even if they fail the screen.

## Outcomes

The primary comparison is the **paired change in recovery at 4×
depth** out of all 64 positions without preselection. Use the original
one-step rule at the winning band's spacing and require all post-search
criteria. Count retained, gained and lost signals and misses with both
methods. Report the difference in percentage points with the linear
2.5th and 97.5th percentiles of 10,000 paired resamples of the 64
positions, NumPy `default_rng(3822026)`. Draw a 10,000 by 64 integer
array over [0,64). Reuse the draws for the other depths. This
describes variation in the chosen positions conditional on their
assigned injections, without accounting for repeats of the signal
design or the exploratory choice of comparison.

Secondary outcomes use the same definition for every other injection,
the limiting-magnitude sensitivity test and the subset passing the
variability screen. Use 64 as denominator for each policy. Show the
two period bands separately at 4×. Count rejected durations, other
failed cuts, half and double periods, and equal peaks close to the
injection without adding them to the primary recovery count.

A score can increase recovery by admitting more spurious signals.
Therefore also report **all** post-search leads in the unaltered
observations and shuffle, with the same source order. An unaltered lead
has unknown truth. One shuffle cannot estimate a population false-alarm
rate. Keep the [fixed-phase diagnostic](../eclipse_selection/METHOD.md#fixed-phase-in-later-observations)
and its one-sided threshold 1/1,280 unchanged for both objectives. Reuse
the later 54,190 observations only after fitting. Include candidates
passing the post-search rules and require a direct match as well for
injections. Show the number with later support. Treat the counts as
descriptive given the reused data, phase coverage and multiple outcomes.

## Method equality and costs

Run stock Astropy 7.2.4, Python 3.12.16 and NumPy 2.5.5 on Linux
x86-64. Check the scoped Rust call on the same stack and CPU.
Use the same inputs and `objective="snr"` on both sides. Require
all defined outputs byte-identical, including all eight arrays and
their layouts, all equal peaks and membership masks, the first
winner and resulting cuts. A no-fit period has negative-infinite
power and six unconstrained values in the original implementation.
Require delegation of that whole grid and exclude those six slots
only at no-fit positions. Check input and method state, warnings,
versions, source revision, binary, worker count and dispatch. Refit
all maxima and no-fit trials independently with Astropy after the run.

**Known systems.** Compare stock Astropy, the previous Rust code at
`bbc9e4f602ef00c17d73f287f457ffd6c625b9e0` and the new Rust code,
each with an independent control for every star. Use the earlier
[balanced six-visit order](../bls_screen/study.py) and five runner
assignments. Use fresh interpreters and one logical CPU. Include
reading the target and preparing photometry, grid and model construction,
both power calls, selecting their first maxima and computing their masks
and cuts. Include entering and leaving the scope. Exclude imports,
launch, input snapshots, output hashing, extra ties and checks.
Record peak process RSS including checks. Record process CPU and
elapsed time separately. The primary timing statistic is the ratio
of summed CPU times on the same 33 stars. Use the
[previous stratified bootstrap and qualification rules](../bls_screen/METHOD.md)
and show all repeat intervals. Withhold speedups if either applicable
control interval escapes 0.95 to 1.05. Report both the comparison
against stock and the incremental comparison against the previous Rust
implementation. Do not transfer ratios from the likelihood study.

**Gaia positions.** Use one independent stock process and one
scoped process per candidate and scenario, alternating which comes
first by the parity of index plus scenario position. Keep the original
[case order](../eclipse_selection/study.py). Record CPU and elapsed
costs for making the grids and running both searches including
delegations. These single visits support absolute costs only.
Keep each completed pair, retain interrupted records and mark any
incomplete cases. No automatic retries or deletion of slow observations.
Do not compare runtimes across different objectives or different
amounts of work.
