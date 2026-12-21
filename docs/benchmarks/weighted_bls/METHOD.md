# Do reported ZTF errors change the recovered periods?

This is a follow-up on the same [33 published binaries](../keller_sample/METHOD.md).
We know the labels, the earlier likelihood outcomes and the initial
selection effects. We have tested 29 periods per band on each star,
used generated data to study the numerical limits, and checked weight
ranges. This plan precedes the full weighted fits. The comparison is
exploratory. We make no claim about how Keller et al. treated errors,
or about a new set of stars.

## One scientific change

Keep the ordered 20,879 observations, time system, per-filter median
shifts and negative magnitudes from [the frozen reader](../../../examples/keller_population.py).
For the comparison call `BoxLeastSquares(t, flux, dy=error)` with each
exposure's archived `magerr`, in magnitudes. Do not clip, renormalize,
resample, add a noise floor, convert to linear flux or remove sources.
[Astropy](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/periodograms/bls/core.py#L280-L320)
uses inverse variances. Measurements with smaller quoted errors then
contribute more weight. The errors can vary with source brightness.
This does not assume that quoted errors are independent or calibrated.

Run both bands at the [original spacing](../../../benchmarks/keller_bls.py)
and oversample 10 on **all** systems, including those failing initial
cuts. Refit every duration and phase at each of 428,950,215 periods per
objective. Use `method="fast"`. Assess `objective="likelihood"` and
`objective="snr"` separately. The [previous comparison](../bls_objective/METHOD.md)
explains why reordering one fit's output cannot stand in for a second fit.
Compare each to the corresponding complete search **without** `dy`.
Verify source and observation order, flux, period, duration and label
identity before comparing winners. Retain the published results for
unit weights even if another method would recover more eclipses.

**Primary outcome.** For likelihood, count systems gaining, losing,
keeping and missing a direct match among the same **15** in-range
Keller Table 1 systems. The first maximum in the original grid and
band order must lie within one frequency step of the published
frequency. Count before applying the post-search cuts. Show the paired
change as counts out of 15. These are selected systems, so use no
population confidence interval or occurrence estimate.

**Secondary outcomes.** Repeat for signal-to-noise. For both
objectives show all 33 systems, using Keller for Table 1 and Burdge
for A4, with the three out-of-range systems identified. Preserve the
[original first-maximum and equal-peak rules](../keller_sample/scoring.py).
Separate later tied matches, half and quarter periods, the initial
screen and the five-point, width and boundary cuts. Report exact
first-peak and membership changes. No change of phase, tolerance
or harmonic after inspection counts as a direct recovery.

For each winning trial also audit the fitted in-window and remaining
weight by replaying the scalar phase bins. Report any remaining
weight smaller than half the light curve's minimum sample weight.
Check the full score, duration and transit time against Astropy before
interpreting this diagnostic. Count the observations selected by
`transit_mask` independently. A bin edge and an unbinned mask need
not select the same observations. Failure of this diagnostic must
remain visible and cannot change selection, parity or timing.

## One computational change

Compare **the same weighted call** on stock Astropy 7.2.4 and two
release builds on Linux x86-64 with AVX2 and FMA, CPython 3.12.16
and NumPy 2.5.5. The previous build is
`5706ec9e4e8d7a92a0aa374beca22709f4fe7e44`, before the
[weighted filter](PROOF.md). Check the source delta, build flags,
binary identities, public method restoration, input and model state,
return type, layouts, aliasing, warnings, grid order, first maximum,
all exact ties, masks and decisions. Compare every defined field by
SHA-256 of its ordered bytes. Repeat the earlier convention for
[undefined results](../../transit-search.md#trials-without-a-valid-fit).
Require negative infinite power and whole-call delegation for such
grids. Replace only the six unspecified fields there on private
comparison copies. Keep these calls in the cost. Verify the stored
winners, tied masks and no-fit positions again with stock Astropy.

For each objective split the same systems across five machines by
index modulo five. Each system gets six fresh interpreters in
[the balanced order](../bls_screen/study.py), two per solver, one
CPU, one thread. That gives 396 visits and 5,147,402,580 requested
periods over both objectives. No timed retries, warm-up exclusions,
or replacement stars. A missing visit prevents a complete result
for its objective. Preserve all completed work. Practice mode uses
the first system on each selected shard and rescales its span to six
days. It contributes no result.

[Use the original estimators](../bls_screen/analysis.py). The main
cost is total CPU time from reading and preparing the photometry
through both grids, scopes, calls, first mask and candidate extraction.
Exclude interpreter startup, imports, verification, journaling and
scoring against published labels. Also show elapsed time, maximum
process RSS and median paired ratios across stars. Resample whole
systems within host 10,000 times, seed 3832026, linear percentile
endpoints at 2.5% and 97.5%. These intervals reflect the mix of these
stars on these runners. Use ratios of totals to compare implementations
within each objective. Do not divide times from different experiments.

Withhold a speed claim unless **both** relevant repeat intervals
are wholly within 0.95–1.05 for the same clock and estimator. Require
a speed ratio above 1.05 with lower limit above 1 for faster, below
0.95 with upper limit below 1 for slower. Otherwise label the result
inconclusive. Always show the original observations and controls.
