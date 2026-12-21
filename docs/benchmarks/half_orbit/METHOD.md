# What if the search can never choose an eclipse longer than half an orbit?

[Keller et al. (2022), `3.1](https://arxiv.org/pdf/2105.14028#page=3)
discarded light curves after the search if the winning eclipse was too
wide. We will compare that policy with applying the **same limit during
the fit**. We keep the period grid unchanged. A newly acceptable peak may
be a spurious detection. Count the additional review work alongside
recovery.

## What is already known?

This is an exploratory change of search policy. We know the
[original search](../bls_screen/README.md), [error-weighted fits](../weighted_bls/README.md),
[forecast tests](../score_forecast/README.md), [unweighted likelihood
injections](../eclipse_selection/README.md) and the [SNR comparison on
binaries](../bls_objective/README.md). The SNR jobs on the Gaia cases
were still in progress when designing this test. We have inspected the
previous winners and duration failures. We have only exercised this
[new search](../../../examples/short_eclipse_search.py) on small artificial
examples. Freeze the decisions here before running it on the full grids.
The paper motivates the threshold. The changed search and evaluation
are ours.

The older **weighted likelihood** search selected a box wider than
half an orbit for 15 of 33 systems in the longer-period band alone.
The original **unweighted likelihood** search rejected 62 of 64
unmodified field curves and 63 of 64 shuffles on duration. A change
that appears promising on known systems could greatly increase the
number of field candidates.

## Run one star

From a [source checkout](../../../README.md#install-with-uv), run
these commands separately. The full grids may take several minutes.
Both commands report the first peak, its in-eclipse count and whether
it passes the remaining cuts. Omit `--errors` for equal weights or
add `--objective snr` for depth signal-to-noise.

```sh
uv run --locked --no-sync python -m examples.short_eclipse_search J1637+4917 --errors
uv run --locked --no-sync python -m examples.short_eclipse_search J1637+4917 --errors --rust
```

## Hold the rest of the fit fixed

Use CPython 3.12, NumPy 2.5.5 and Astropy 7.2.4 on Linux x86-64 with
one worker. Take every trial from both existing grids, in increasing
frequency order with the short-period band first. Keep the times,
quality selections, median offsets by filter, negated magnitudes,
reported errors when used, frequency spacing, phase sampling,
oversampling of ten and scoring objective. Require the recorded input
and period digests. Do not refit a period or shift the phase after
selecting the first maximum.

At each trial retain the original durations whose **fitted** widths
are at most half the period. Astropy's fast method rounds to whole
phase bins. Apply the limit to that effective width. Take the first
maximum among the remaining boxes. Still reject periods within
0.0005 day of 0.02 or 0.1 day and peaks with fewer than five detections
in Astropy's `transit_mask`. Do not look for another winner if either
test fails. Show the effect of the earlier variability screen separately.
See the [argument and test obligations](PROOF.md).

## Paired outcomes

* **Known binaries**. Search all 33 systems on the original 20,879
  observations. Use equal weights and reported magnitude errors, each
  with likelihood and depth SNR. The primary question is the change in
  first-peak matches **after** post-search cuts with reported errors and
  likelihood for the 15 in-range Table 1 systems. A direct match is within
  one frequency step at the spacing of the winning band. Keep the
  same [period labels](../keller_sample/scoring.py) for other systems.
  Report first matches before cuts, the other three settings, ties,
  vetoes and candidate counts. Do not call a harmonic a direct match.
  Replay all four predictions on the [same 45,673 later
  observations](../score_forecast/METHOD.md) with the same 1/2,640
  phase threshold. No optimization on later points.
* **Field cases**. Use both unweighted scores for the same
  [384 cases at 64 Gaia positions](../bls_objective/METHOD.md),
  including the ineligible one as a miss. Count gains in accepted
  one-step recovery at four times the median error with likelihood,
  relative to the same score with the cut applied after fitting. Also
  report 2×, 8× and the 4× limiting-magnitude test. Count every accepted
  lead on unmodified and shuffled data. Retain signals lost at any
  stage in the denominator. Use the same later fixed-phase statistic
  and 1/1,280 threshold as before. These field scenarios do not test
  error weighting.
* For each comparison print both totals, gains, losses, unchanged hits
  and joint misses. For the injections resample the 64 positions in
  pairs 10,000 times using `default_rng(3822026)` and retain the same
  indices for every scenario. Use 2.5th and 97.5th linear percentiles
  of the change in percentage points. These intervals describe the
  mix of these positions and assigned signals. Reusing archived
  outcomes, cuts and epochs precludes a discovery significance or
  population estimate. One shuffle per source is a control for review
  load, insufficient for estimating a survey false-alarm rate.

## Verification before interpretation

For every binary, band, weighting and objective, recover all eight
original arrays with the installed accelerator and compare them with
the archived Astropy digests. Keep the unchanged part of that solution.
On every contiguous run where at least one width disappears, compare
the complete restricted Astropy and Rastropy outputs. Require matching
layouts, ordered maxima, masks, model and input state, warnings and
execution paths. At undefined fits compare positions, period and
negative-infinity power only. Verify the [shorter calculation](PROOF.md)
against these direct fits before using it for field cases.

For field cases, verify the **first maximum** by the subset argument,
using the archived unrestricted reference. Reconstruct competitive
periods as needed and check each required refit against Astropy. Show
the number of periods resolved by the argument versus actually fitted.
Do not claim an array-by-array comparison of the entire restricted field
periodogram. Report failures explicitly and withhold the corresponding
complete comparison if any case is unresolved.

A single validation pass can measure computational work and memory.
It cannot establish a speedup. Keep it separate from the
[matched comparisons](../weighted_bls/README.md). The Astropy and
Rastropy names always refer to implementations of the **same** policy.
