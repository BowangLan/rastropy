# What can WISE see between visits?

[Design](METHOD.md) · [Integration proof](PROOF.md) · [Explore](compare.html) ·
[All settings](rates.csv) · [Exact calendar lengths](sources.csv)

Suppose a field source brightens in both infrared bands by half
its median flux. For a **365-day pulse**, the search recovered
**17.34%** of possible start dates across 582 field
sources. For **180 days** that fell to **0.71%**.
The paired difference was **16.62 percentage points**
(95% interval 14.51 pp to 18.84 pp).

This is a test of synthetic signals on measured visits. The background
variability is unknown. The results do not estimate an astrophysical
flare rate or completeness of the original WISE catalog.

![Coverage and recovery by duration](calendar.svg)

## How much of the calendar was observable?

Of 582 sources, 270 had no usable visit,
304 had fewer than two for an initial fit and 328
had fewer than three for a recovery. These counts overlap. We kept all
sources in the denominator. We weighted each source equally and
integrated the start time over its entire allowed interval.

To be eligible, a pulse must cover at least two visits and leave at
least one outside. The “all” column counts pulses covering all the
visits when there are at least two. The first four percentages
partition the calendar. The last column counts sources for which **no**
start time had enough coverage.

| Days | No visit | One visit | All inside | Eligible (95%) | No eligible date |
|---:|---:|---:|---:|---:|---:|
| 30 | 95.67% | 4.33% | 0.0000% | 0.00% (0.00% to 0.00%) | 582 |
| 90 | 87.11% | 12.89% | 0.0000% | 0.00% (0.00% to 0.00%) | 582 |
| 180 | 75.27% | 23.91% | 0.0006% | 0.83% (0.73% to 0.93%) | 353 |
| 270 | 72.08% | 17.87% | 0.0416% | 10.01% (8.86% to 11.18%) | 335 |
| 365 | 69.91% | 9.54% | 0.0632% | 20.48% (18.12% to 22.89%) | 333 |
| 540 | 67.43% | 8.18% | 0.0740% | 24.31% (21.66% to 26.97%) | 332 |
| 730 | 64.86% | 7.85% | 0.0857% | 27.21% (24.30% to 30.09%) | 331 |

## What did the detector recover?

For the one-year pulse, only **20.48%** of start dates were
eligible. Of these, **84.64%** led to a recovery.
A recovery needs a selected bright run in both bands, at least two
injected visits in the run and at least half of the union in common.

“No run”, “other run” and “found” use **all** starts as the denominator
and sum to eligibility before rounding. “If eligible” divides found
time by eligible time and is undefined (—) without coverage. “Ever”
counts sources with at least some recovered time. It says nothing
about the remaining fraction of the calendar for those sources.

| Days | No run | Other run | Found at +50% (95%) | If eligible | Ever |
|---:|---:|---:|---:|---:|---:|
| 30 | 0.000% | 0.000% | 0.00% (0.00% to 0.00%) | — | 0 |
| 90 | 0.000% | 0.000% | 0.00% (0.00% to 0.00%) | — | 0 |
| 180 | 0.114% | 0.000% | 0.71% (0.62% to 0.81%) | 86.26% | 202 |
| 270 | 1.560% | 0.000% | 8.45% (7.37% to 9.56%) | 84.41% | 220 |
| 365 | 3.147% | 0.000% | 17.34% (15.12% to 19.63%) | 84.64% | 225 |
| 540 | 4.267% | 0.000% | 20.04% (17.65% to 22.56%) | 82.45% | 229 |
| 730 | 5.142% | 0.007% | 22.06% (19.50% to 24.73%) | 81.07% | 227 |

## Does a brighter signal help?

Each column adds a constant in **each** band, using that band's median
flux or median reported error. No dates, errors or quality flags
change. A measurement error does not include every kind of variability.
The intervals in [rates.csv](rates.csv) use 10,000 resamples of full
sources, paired across settings. They describe sensitivity to the
sources in this sample. They do not correct for selection or shared
systematics.

| Days | +25% flux | +50% flux | +100% flux | +4 median errors | +8 median errors |
|---:|---:|---:|---:|---:|---:|
| 30 | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| 90 | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| 180 | 0.18% | 0.71% | 0.82% | 0.00% | 0.44% |
| 270 | 2.20% | 8.45% | 9.94% | 0.06% | 5.47% |
| 365 | 4.52% | 17.34% | 20.34% | 0.12% | 11.22% |
| 540 | 4.93% | 20.04% | 24.11% | 0.19% | 13.59% |
| 730 | 5.25% | 22.06% | 26.96% | 0.28% | 15.38% |

## How do the observing conditions compare?

The following comparisons use 365 days and +50% flux. The first four
visit groups partition the sample. Each error group requires at least
three visits. The split is the median (6.4775%) of the larger of
the two per-band ratios of median error to median flux.

| Group | Sources | Median visits | No eligible date | Eligible | Found | If eligible |
|---|---:|---:|---:|---:|---:|---:|
| All sources | 582 | 1 | 333 | 20.48% | 17.34% | 84.64% |
| 0–3 visits | 341 | 0 | 332 | 0.05% | 0.00% | 0.00% |
| 4–8 visits | 35 | 6 | 1 | 6.46% | 3.65% | 56.53% |
| 9–15 visits | 44 | 12 | 0 | 22.85% | 14.40% | 63.00% |
| 16+ visits | 162 | 20 | 0 | 65.89% | 57.58% | 87.40% |
| Lower errors | 127 | 20 | 0 | 68.27% | 59.60% | 87.31% |
| Higher errors | 127 | 11 | 5 | 25.60% | 19.85% | 77.51% |

Of the 127 lower-error sources, 125 had at least
16 visits. Among the 127 higher-error sources, only 37
did. The raw gap of **+39.76 percentage points** combines
measurement precision, coverage and other differences between objects.

## What if both groups had the same mix of visit counts?

![Original and reweighted error groups](errors.svg)

This **exploratory** check was added after seeing the group differences.
At each exact visit count, use the smaller of the two group sizes as
the common weight. Take the mean recovery within each count and group
using every available source. Average these means with the common
weights. Counts absent from either group get zero weight. See the
[integer totals and weights](balance.csv) and [calculation](balance.py).

Only 7 visit counts occur in both groups. Of the original
sources, 100 and 58 contribute. The weights sum to
26 on each side. This changes the population being compared.

| Group after weighting | Eligible | Found | If eligible |
|---|---:|---:|---:|
| Lower errors | 58.10% | 48.75% | 83.92% |
| Higher errors | 54.50% | 50.28% | 92.25% |

The adjusted difference is **-1.53 percentage points**.
Omitting each shared visit count in turn gives differences from
-2.87 to +1.16 points. The sign is sensitive to
which counts remain. Visit dates and source properties still differ.
This comparison cannot show that larger errors improve detection.

## How much does a faster solver save?

The [recorded comparison](https://github.com/BowangLan/rastropy/actions/runs/50769146353)
ran on one logical CPU of a AMD EPYC 9V74 80-Core Processor. It used the
[full wheel](https://github.com/BowangLan/rastropy/releases/tag/preview-20261221-c4cadf2) and the
[measuring revision](https://github.com/BowangLan/rastropy/tree/a0ece46e2f221635397484f5f815cf578cfc83db).

![CPU time for the experiment and just the fits](timing.svg)

All **9,549 distinct eligible visit slices** ran at five
brightness levels and in two bands. An untimed dispatch check confirmed
**95,490 Rust fits and zero fallbacks**. Both libraries agreed
on 567,479 boundaries and the detector results. Every
measured visit reproduced the reference fingerprints. The [archive](evidence/stock.json.xz)
retains the numerical results from Astropy. The matching Rust payload
had identical bytes. This is empirical evidence on the specified inputs.

The experiment starts with 3,996 prepared visits and includes
calendar integration, constructing signals, fitting, finding bright runs
and counting recoveries. It excludes loading photometry, verification,
bootstrap resampling and charts. Fitting is a subset of that work.

Times below are in seconds. The medians and paired comparisons use
eight rounds. The saving and ratio are medians of **within-round**
differences and ratios. We report 95% intervals from 10,000 paired
resamples, with CPU time as the primary clock.

| Clock | Stage | Astropy | Rastropy | Saved (95%) | Ratio (95%) | Decision |
|---|---|---:|---:|---:|---:|---|
| CPU | Experiment | 91.879 | 6.117 | 85.733 (85.106 to 86.061) | 14.98× (14.80 to 15.12) | Faster |
| CPU | Fitting | 86.475 | 0.733 | 85.742 (85.037 to 86.023) | 117.48× (116.55 to 118.09) | Faster |
| Elapsed | Experiment | 91.890 | 6.119 | 85.744 (85.115 to 86.071) | 14.98× (14.80 to 15.11) | Faster |
| Elapsed | Fitting | 86.486 | 0.733 | 85.753 (85.047 to 86.035) | 117.48× (116.31 to 118.10) | Faster |

Each round also includes an independent repeat per solver.
Both repeat intervals must stay within 0.95 to 1.05 for a ratio
to be reported. We kept every measured round.

| Clock | Stage | Astropy / repeat (95%) | Rastropy / repeat (95%) |
|---|---|---:|---:|
| CPU | Experiment | 0.99497 to 1.01249 | 1.00148 to 1.01177 |
| CPU | Fitting | 0.99479 to 1.01230 | 0.99724 to 1.01934 |
| Elapsed | Experiment | 0.99499 to 1.01248 | 1.00143 to 1.01177 |
| Elapsed | Fitting | 0.99480 to 1.01230 | 0.99732 to 1.01940 |

Median process peak memory was 196.1 MiB with Astropy and
201.7 MiB with Rastropy. Memory includes interpreter and
setup costs. [Every visit](visits.csv) includes the unscored warm-up
and both repeats. See the [timing journal](evidence/journal.jsonl).

## Reproduce a percentage

In [sources.csv](sources.csv), select a duration and add
`flux50_recovered_ticks` across all 582 sources. Divide by
the sum of `calendar_ticks` to get recovery for +50% flux. Divide by
the sum of `eligible_ticks` for conditional recovery when it is defined.
One tick is 1/137,438,953,472 of a day. Durations have different
denominators because each pulse has to end by MJD 59945.
