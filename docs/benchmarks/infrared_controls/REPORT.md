# What does the flare search find in nearby sources?

[Design](METHOD.md) · [Pair table](outcomes.csv) · [Explore the light curves](compare.html)

**0 / 582 (0.00%)** nearby sources triggered a two-band
lead. Only 278 had enough visits for a fit. Their true
variability is unknown. The 95% Wilson score interval for leads among
all matches is 0.00% to 0.66%.

Resampling a set containing no flags can only return zero flags.
The zero-width bootstrap interval below gives no information about
an unseen population. None of the rates here estimates the chance
of a false positive. We measured the chance of detecting an added
signal separately on the 241 eligible comparison curves.

<picture>
  <source media="(max-width: 640px)" srcset="outcomes-mobile.svg">
  <img src="outcomes.svg" alt="Out of 582 pairs, 116 hosts and 0 nearby sources triggered a flag. At the chosen visits 0 already overlapped. Injections at four times and eight times the median error led to 4 and 141 recoveries.">
</picture>

## What did the unaltered observations show?

| Selection | All matched pairs | Paired 95% interval |
|---|---:|---:|
| Nearby source flagged | 0 / 582 (0.00%) | 0.00% to 0.00% |
| Published flare host flagged | 116 / 582 (19.93%) | 16.67% to 23.37% |
| Difference, host minus nearby | +19.93 pp | 16.67 pp to 23.37 pp |

The intervals resample whole pairs. The difference is in percentage
points. The Wilson interval treats the nearby sources as independent
Bernoulli observations. Neither method accounts for spatial correlations
or selection effects.

| On the same pair | Nearby flagged | Nearby unflagged |
|---|---:|---:|
| Host flagged | 0 | 116 |
| Host unflagged | 0 | 466 |

The peak in **109 of 582** hosts landed within 90 days
of its catalog date. For the other member of each pair, **0
of 582** peaks fell within 90 days of the host's date. Those coincidences
can reflect shared observing windows. There is no independent flare label
for the nearby objects.

## How similar were the visits?

Both bands were fit for 565 hosts and 278 nearby
sources. In 276 pairs both objects had enough visits to fit.
Every pair counts, including missing and short series. Below, signed
differences use host minus nearby source. Clean exposures include
observations in groups smaller than the required three exposures per visit.

| Per pair | Total | Mean | Median | Range |
|---|---:|---:|---:|---:|
| Visits, host | 6,727 | 11.56 | 10.5 | 0 to 22 |
| Visits, nearby | 3,996 | 6.87 | 1 | 0 to 22 |
| Visits, signed difference | 2,731 | 4.69 | 4 | -18 to 20 |
| Visits, absolute difference | 3,183 | 5.47 | 5 | 0 to 20 |
| Clean exposures, host | 81,404 | 139.87 | 111 | 2 to 1442 |
| Clean exposures, nearby | 42,174 | 72.46 | 13 | 0 to 1853 |
| Clean exposures, signed difference | 39,230 | 67.41 | 57.5 | -411 to 578 |
| Clean exposures, absolute difference | 44,610 | 76.65 | 60.5 | 0 to 578 |

The match controls for proximity, color, brightness and formal errors.
Cadence, real variability, source type and correlated noise may differ.
The selected hosts already have reported flares. The difference between
the two groups cannot estimate survey completeness or contamination.

## How many sources had enough data?

We added this [secondary comparison](COVERAGE.md) after inspecting
the exposure and visit counts, before fitting the comparison sources.
All pairs entered the primary count. Among sources with enough
visits to fit, the fractions flagged were **116 / 565 (20.53%)**
for published hosts and **0 / 278 (0.00%)** for
nearby sources. These two denominators include different sets of objects.

<picture>
  <source media="(max-width: 640px)" srcset="coverage-mobile.svg">
  <img src="coverage.svg" alt="Two visits or more for 565 hosts and 278 nearby sources.">
</picture>

Each row below counts exposures and unique sources remaining after
that step and every previous step. A source can retain many acceptable
exposures without three in the same visit.

| Through this step | Host exposures | Hosts | Nearby exposures | Nearby sources |
|---|---:|---:|---:|---:|
| All exposures | 224,322 | 582 | 215,549 | 582 |
| Before the date limit | 195,471 | 582 | 187,687 | 582 |
| Associated with the source | 192,975 | 582 | 185,143 | 582 |
| Nearest at each time | 192,975 | 582 | 185,143 | 582 |
| NEOWISE quality | 152,945 | 582 | 119,698 | 582 |
| Clean flags in both bands | 148,419 | 582 | 115,523 | 577 |
| W1 photometry and error | 141,027 | 582 | 107,995 | 575 |
| W2 photometry and error | 81,404 | 582 | 42,174 | 464 |
| In visits of at least three exposures | 79,252 | 579 | 39,766 | 312 |

Among NEOWISE exposures with finite W2 uncertainty after the
nearest-row rule, median W2 errors were **0.200 mag**
for hosts (157,085 exposures) and **0.261 mag**
for nearby sources (134,432 exposures). The upper limit for
an individual exposure was 0.2 mag. The medians weight each exposure
equally. A well-sampled source contributes more measurements.

### What if both members have enough visits?

Each row uses the same visit minimum for both sources. The four
rightmost columns partition that row. The rows are nested.

| Visits each | Pairs | Hosts flagged | Nearby flagged | Both | Host only | Nearby only | Neither |
|---|---:|---:|---:|---:|---:|---:|---:|
| Any | 582 | 116 / 582 (19.93%) | 0 / 582 (0.00%) | 0 | 116 | 0 | 466 |
| ≥ 2 | 276 | 96 / 276 (34.78%) | 0 / 276 (0.00%) | 0 | 96 | 0 | 180 |
| ≥ 4 | 239 | 86 / 239 (35.98%) | 0 / 239 (0.00%) | 0 | 86 | 0 | 153 |
| ≥ 8 | 205 | 77 / 205 (37.56%) | 0 / 205 (0.00%) | 0 | 77 | 0 | 128 |

A coverage restriction changes which objects enter the comparison.
It cannot supply the missing observations or explain why the
measurement errors differ. The paired search still uses the same
quality cuts and fits in every row.

## Can the search recover two bright visits?

Of the 582 nearby sources, 241 had at least four usable visits.
Each injection added four or eight times each band's median error
at the same two preassigned interior visits. No time or uncertainty
changed. The remaining 341 sources count as misses.

A hit requires the selected run and the injection to share at least
half the visits in their union. A new hit requires that the original
lead did not already meet that test. An unrelated lead elsewhere in
the curve can still win. “Before injection” tests the same positions
on the unaltered light curves.

| Overlap | All pairs | Paired 95% interval | Eligible for an injection |
|---|---:|---:|---:|
| Before injection | 0 / 582 (0.00%) | 0.00% to 0.00% | 0 / 241 (0.00%) |
| 4× | 4 / 582 (0.69%) | 0.17% to 1.37% | 4 / 241 (1.66%) |
| 4× new | 4 / 582 (0.69%) | 0.17% to 1.37% | 4 / 241 (1.66%) |
| 8× | 141 / 582 (24.23%) | 20.79% to 27.84% | 141 / 241 (58.51%) |
| 8× new | 141 / 582 (24.23%) | 20.79% to 27.84% | 141 / 241 (58.51%) |

| Nearby visits | Pairs | Attempts | Before | 4× hits | 4× new | 8× hits | 8× new |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0–3 | 341 | 0 | 0 | 0 | 0 | 0 | 0 |
| 4–8 | 35 | 35 | 0 | 3 | 3 | 28 | 28 |
| 9–15 | 44 | 44 | 0 | 0 | 0 | 31 | 31 |
| 16+ | 162 | 162 | 0 | 1 | 1 | 82 | 82 |

These trials test a fixed positive increment in the stacked data.
They omit the effect of additional photons on measurement uncertainty
and any dependence on a physical flare shape. Two successive visits
can be far apart in calendar time.

## Which sources entered?

[NEWS queries](queries.json) returned 89,980 catalog
rows across 676 fields in 117 batches.
The row count includes any overlap of search areas. The matching step
considered 7,224 [eligible alternatives](eligible.csv)
before reserving a name for a single host.

| First applicable outcome | Host count |
|---|---:|
| No bare AllWISE ID | 147 |
| No unique NEWS match within two arcseconds | 0 |
| Catalog probability or photometry cut | 10 |
| No eligible neighbor | 84 |
| All eligible neighbors already assigned | 0 |
| Matched | 582 |

[All 823 decisions](selection.csv) · [Matched positions and photometry](pairs.csv)

| Catalog match | Minimum | Median | Mean | Maximum |
|---|---:|---:|---:|---:|
| Separation (arcsec) | 36.2499 | 415.1956 | 396.3110 | 599.9669 |
| W1 difference (mag) | 0.0010 | 0.0695 | 0.0999 | 0.4330 |
| W2 difference (mag) | 0.0000 | 0.0730 | 0.1047 | 0.4950 |
| Color difference (mag) | 0.0000 | 0.0480 | 0.0624 | 0.2000 |
| W1 error ratio | 1.0000 | 1.0370 | 1.0561 | 1.4516 |
| W2 error ratio | 1.0000 | 1.0574 | 1.0759 | 1.4324 |

The differences use absolute values. Each ratio divides the larger
catalog error by the smaller one. Matching used the original data
at catalog precision. Values above are rounded for display.

[IRSA cone searches](field.json) returned 215,549 rows
for the nearby sources. Combining these with 224,322
previously archived host exposures gave the following sequence.

| Stage | Rows |
|---|---:|
| All exposures | 439,871 |
| Eligible measurements | 383,158 |
| Associated measurements | 378,118 |
| Nearest per object and timestamp | 378,118 |
| Clean exposures | 123,578 |
| Exposures contributing to a visit | 119,018 |
| Stacked visits | 10,723 |

## What did the faster fit save?

<picture>
  <source media="(max-width: 640px)" srcset="comparison-mobile.svg">
  <img src="comparison.svg" alt="Median CPU time for the FITS to CSV job was 1.73 s with Astropy and 403.92 ms with Rastropy. 4.29× faster.">
</picture>

The same program reads a local FITS file, stacks visits, runs
Bayesian Blocks, selects joint leads and writes a CSV. Only the
imported fitting function changes. The **1,686 fits**
all reached Rust in every accelerated visit. The accelerated timer
includes recording which fits ran in Rust. No injection is timed.

Times are in milliseconds. The first two columns of numbers are
medians. Savings and ratios use the median of the eight within-round
comparisons and their paired 95% intervals. Subtracting or dividing
the rounded medians can give different results.

| Clock | Stage | Astropy | Rastropy | Saved (95%) | Ratio (95%) | Decision |
|---|---|---:|---:|---:|---:|---|
| CPU | FITS to CSV | 1726.262 | 403.923 | 1321.688 (1315.70 to 1355.15) | 4.289× (4.234 to 4.337) | Faster |
| CPU | Fits only | 1341.772 | 16.783 | 1324.629 (1317.43 to 1357.84) | 80.098× (79.033 to 81.662) | Faster |
| Elapsed | FITS to CSV | 1726.369 | 403.945 | 1321.755 (1315.84 to 1355.28) | 4.289× (4.234 to 4.337) | Faster |
| Elapsed | Fits only | 1341.851 | 16.785 | 1324.701 (1317.55 to 1357.93) | 80.094× (78.973 to 81.664) | Faster |

Both implementations also ran independently a second time in each
round. A ratio is withheld if either repeat interval falls outside
0.95 to 1.05, even if the times appear far apart. Intervals below
compare the primary visit to its repeat. The decision uses the full
precision of each bound.

| Clock | Stage | Astropy repeat | Rastropy repeat |
|---|---|---:|---:|
| CPU | FITS to CSV | 0.98807 to 1.02115 | 0.99113 to 1.01359 |
| CPU | Fits only | 0.98056 to 1.02146 | 0.98025 to 1.00702 |
| Elapsed | FITS to CSV | 0.98810 to 1.02100 | 0.99106 to 1.01351 |
| Elapsed | Fits only | 0.98056 to 1.02144 | 0.97968 to 1.00778 |

The machine reported **INTEL(R) XEON(R) PLATINUM 8573C**. Each process used CPU
0, CPython 3.12.16, NumPy 2.5.5 and Astropy 7.2.4.
Median process peak memory was 271.1 MiB for Astropy
and 271.1 MiB for Rastropy, including preparation.
[All timed visits](visits.csv) include the unscored warm-up round.
[Full estimates](summary.json) retain both clocks and the decisions.

The paired design estimates variation across eight rounds on one
machine. It excludes downloads, interpreter startup, imports,
FITS conversion, verification and comparison with catalog dates.
Different input files and hardware can change the result.

## Did the method change any outcomes?

Both methods agreed byte for byte on the same host. We checked
the original and injected inputs, every fitted boundary, both
baselines, visit masks, final choices and all CSV fields. Every
accelerated fit used the public Rust implementation. A source with
fewer than two visits has no fit, with an empty candidate in the CSV.

| Input and results | Single-band fits | Returned edges | Fits with a split |
|---|---:|---:|---:|
| [Observed](evidence/stock/original.csv) | 1,686 | 10,128 | 1,420 |
| [Nearby + 4×](evidence/stock/add4.csv) | 556 | 2,805 | 483 |
| [Nearby + 8×](evidence/stock/add8.csv) | 556 | 2,886 | 485 |

[Recorded visits and partitions](evidence/stock/replay.json.xz) include
both bands for all eligible objects. The [journal](evidence/journal.jsonl)
retains separate digests from the stock and Rust processes. Only one
copy of the identical CSVs and replay file is needed.
A separate scalar check reconstructs visit membership, block summaries
and peak choices. The `--refit` command checks each fit again with
Astropy from the saved visit values.

The agreement is empirical. Exact boundary agreement for these
curves cannot prove equivalence for every permitted input or turn
a detection into a verified physical event. The
[magnitude conversion](../infrared_survey/README.md#why-can-a-replay-differ-on-another-computer)
can change some low bits between processors. Recreate the fit from
the stored inputs when checking the same float values.

In a separate [untimed replay](photometry.json) we prepared the FITS
data again on an AMD EPYC system. The original measurement used a
Xeon Platinum 8573C. Of 21,446 two-band visit values, 1,026 fluxes
and 1,418 uncertainties changed in the lowest bits. Repeating stock
Astropy with the local inputs preserved all 2,798 boundary arrays,
variability flags, candidates and peak dates. Of the observed leads,
33 scores changed, by at most 2.14 × 10⁻¹⁵ in relative terms. For
the two injection levels 0 and 43 scores changed, respectively.
Consequently a CSV produced on another processor can differ even
when both runs use stock Astropy. The [diagnostic](photometry.py)
compares the stored and locally prepared inputs on your machine.

[Measurement source](https://github.com/BowangLan/rastropy/tree/71bc20f5511670c816979fb0bb44d2d787b7dec7) ·
[Workflow](https://github.com/BowangLan/rastropy/actions/runs/50749358277) ·
[Data credit](METHOD.md#data-credit) · [Reproduce](README.md)
