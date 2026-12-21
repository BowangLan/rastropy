# Do predicted eclipses stand out years later?

We took the first peak of each [box search](../bls_objective/README.md)
and kept its period, duration and center fixed. For 33 known binaries,
we then checked the brightness **inside and outside those windows** on
45,673 later ZTF measurements from 2020–25. These data played no role
in choosing the peaks. We have used them in other studies of the same
stars. This comparison is exploratory.

[Study plan](METHOD.md) · [All 66 equal-weight forecasts](equal.csv) ·
[Discovery periods](../bls_objective/periods.csv) · [Data and credit](../keller_sample/METHOD.md#data-credit)

## Changing the score with equal weights

Switching from likelihood to depth signal-to-noise (SNR) raised
average dimming contrast from **0.451 to 0.510**. Eight forecasts
improved, four worsened and 21 were identical. The two fits chose
different eclipse windows for 12 stars. Those 12 had different masks
on both the discovery dates and the later dates.

<picture>
  <source media="(max-width: 640px)" srcset="contrast-mobile.svg">
  <img src="contrast.svg" alt="Later contrast rose on eight stars and fell on four. J0935+1619, J1905+3134 and J1513+7037 each gained more than 0.63. The other 21 stars had identical contrast.">
</picture>

Each contrast compares every inside observation with every outside
one. Subtract the fraction of pairs in which the inside point is
brighter from the fraction in which it is fainter. A value of +1
means every inside point was fainter. The score measures **ordering**.
It has no magnitude units. We give each star equal weight.

**How much do three stars matter?** The median change was zero.
Leaving out any one star gave a mean change between +0.0405 and
+0.0685. Removing the three largest increases together left a mean
change of −0.00005 across the other 30 stars. We chose that check
after seeing the results. The primary result includes all 33.

### J1513+7037

This is the [additional published period match](../bls_objective/README.md)
in the SNR search. The initial screen would have removed the star.
Of 1,612 later measurements, the likelihood window selected **1,215**
and the SNR window selected **41**. The latter selected the fainter
point in 53,286 of 64,411 pairs and the brighter point in 11,125.
Its contrast was +0.655 compared with +0.018 for likelihood.

Even a perfect separation at the SNR window could only reach a phase
fraction of 0.000387. The required fraction is about 0.000379.
The measured fraction was 0.0444. The extra match therefore did
not pass this separate phase check.

## Could the observing dates support the test?

For each window we rotate the phase through a complete cycle, leaving
the observations fixed. We measure the fraction of the cycle producing
a positive standardized rank score at least as large as the one at
the predicted phase. The [planned threshold](METHOD.md#phase-diagnostic)
is 1/2,640, allowing for 33 stars, two scores and two weighting choices.
These first two fits use equal weights. We keep the full denominator.

| Forecast | All windows | Too few points | Timing precludes a pass | Pass possible | Passed |
|---|---:|---:|---:|---:|---:|
| Likelihood | 33 | 0 | 25 | 8 | 0 |
| Depth SNR | 33 | 0 | 26 | 7 | 0 |

Every window had at least five observations on each side. For 51,
too many rotations reproduce the predicted membership for any
brightness values to pass. We checked the [limit](../PHASE.md) by
intersecting the allowed phase intervals and by evaluating ideal
dimming. A failed rotation test cannot exclude a physical eclipse.

| Discovery cuts | Likelihood windows | Could pass | Depth SNR windows | Could pass |
|---|---:|---:|---:|---:|
| None | 33 | 8 | 33 | 7 |
| Initial only | 29 | 6 | 29 | 6 |
| Post-search only | 25 | 7 | 31 | 7 |
| Both | 24 | 6 | 27 | 6 |

The two scores share stars and measurements. The rotation calculation
assumes uniform relative phase. Evolution of the period, calibration
changes, missed detections and correlated noise limit interpretation.
The number of matches among these known binaries cannot estimate the
yield on a survey.

## Reproduce the equal-weight comparison

Use the [locked source environment](../../../README.md#install-with-uv).
The ordinary check verifies recorded inputs and peaks, the disjoint
observation IDs, filter alignment, all 66 later masks and the exact
rank and rotation calculations. Add `--git --refit` with full history
to verify the timed source files, rebuild the original SNR trial axes
and replay the winning and undefined positions. The check does not
rerun every periodogram.

```sh
uv run --locked --no-sync python -B -m docs.benchmarks.score_forecast.equal --check
uv run --locked --no-sync python -m pytest -q tests/test_ztf_score_forecast.py tests/test_phase_coverage.py
```

The [CSV](equal.csv) records periods, durations and centers in days.
Each center uses the first discovery HJD as its origin. `mask` covers
the discovery dates and `later_mask` the later dates, both hashed in
exposure order. `brighter`, `fainter` and `equal` count pairs. The
contrast numerator and denominator use lowest terms. Blank phase
fractions mark nonpositive contrast. Original binary64 phases are
rounded by the period reduction. The subsequent length comparisons
are exact on those reduced values. The chart shows rounded results.
