# Searching beyond the variability screen

[Overview](README.md) · [Study plan](METHOD.md) · [Reporting choices](ANALYSIS.md) ·
[Every source and scenario](stars.csv) · [Per-band timings and routes](bands.csv)

We tested all eligible cases in both Astropy and the public Rastropy
scope, retaining the same scientific decisions. The conclusions are
conditional on these positions, observations and idealized injections.
Read [the limits and data credits](METHOD.md) before interpreting the counts.

## How many injected eclipses passed?

Each depth uses **the same 64 stars**. Depth is a multiple of the
star's median discovery magnitude error. The screen runs on each
modified light curve. Full search keeps every eligible source.
A recovery requires the first maximum within one winning-band
frequency step of the injection and all post-search cuts. The
increment equals extra recoveries divided by 64, in percentage
points. Brackets show the [paired 95% bootstrap interval](ANALYSIS.md).

| Depth | Screened hits | Full hits | Extra hits | Gain, points | Extra searches | Extra Rust scope CPU min |
|---|---:|---:|---:|---:|---:|---:|
| 2× | 5 | 9 | 4 | 6.25 [1.56, 12.50] | 47 | 36.12 |
| 4× | 19 | 21 | 2 | 3.12 [0.00, 7.81] | 25 | 18.96 |
| 8× | 35 | 36 | 1 | 1.56 [0.00, 4.69] | 13 | 9.48 |
| 4× with limit | 17 | 19 | 2 | 3.12 [0.00, 7.81] | 30 | 22.38 |

A zero gain in the sample cannot exclude a gain elsewhere. The
bootstrap resamples these stars and cannot invent unseen outcomes.
The last row is a sensitivity check. Keep it separate from the
three principal depths and from unaltered measurements.

### First peak and alternative periods

Count within one step before the post-search cuts. An alternative tie
is counted only if the first maximum missed. Harmonics and alternate
ties never change the primary outcome. All counts are over 64 sources.

| Depth | Direct | Direct but rejected | Only a tie matched | Half period | Double period |
|---|---:|---:|---:|---:|---:|
| 2× | 9 | 0 | 1 | 0 | 0 |
| 4× | 21 | 0 | 1 | 0 | 0 |
| 8× | 37 | 1 | 9 | 0 | 1 |
| 4× with limit | 19 | 0 | 1 | 0 | 0 |

## Does the phase predict a later dip?

The 54,190 later measurements did not enter the search. Keep the
fitted period, duration, center and discovery time origin fixed.
Require a fainter in-window rank sum, at least five observations
on each side of the mask and rotation tail area ≤ 0.05/64.
[Exact phase test](METHOD.md#fixed-phase-in-later-observations).

Each cell gives **candidates / candidates with later phase support**.
For real and shuffled data a candidate is any lead passing the
post-search cuts. For injections it must also match the injected
period. The last column counts *all* post-search leads without
requiring the correct period.

| Data | Screened | Full | Additional | All full-search leads |
|---|---:|---:|---:|---:|
| Observed | 0 / 0 | 1 / 0 | 1 / 0 | 1 |
| Shuffled | 0 / 0 | 0 / 0 | 0 / 0 | 0 |
| 2× | 5 / 0 | 9 / 0 | 4 / 0 | 11 |
| 4× | 19 / 0 | 21 / 1 | 2 / 1 | 25 |
| 8× | 35 / 1 | 36 / 1 | 1 / 0 | 45 |
| 4× with limit | 17 / 0 | 19 / 1 | 2 / 1 | 24 |

### How often could the phase check have worked?

We added this [diagnostic](../PHASE.md) after investigating a separate [33-binary sample](../eclipse_update/README.md). It leaves the pass rule and recovery scores unchanged. Consider only candidates from the full search, with the correct period also required for injections. Too few dates can rule out a pass. So can the spacing of those dates, if more than 1/1,280 of all window positions select the identical observations. A pass being possible says nothing about its likelihood.

| Data | Candidates | Missing or insufficient coverage | Ruled out by timing | Pass possible | Passed |
|---|---:|---:|---:|---:|---:|
| Observed | 1 | 0 | 0 | 1 | 0 |
| Shuffled | 0 | 0 | 0 | 0 | 0 |
| 2× | 9 | 0 | 1 | 8 | 0 |
| 4× | 21 | 0 | 12 | 9 | 1 |
| 8× | 36 | 0 | 22 | 14 | 1 |
| 4× with limit | 19 | 0 | 9 | 10 | 1 |

One shuffle per star preserves the observing times, marginal
brightness and filter membership. It can disrupt correlated noise.
The unaltered sources have unknown truth. Neither sample establishes
a false-positive rate. Phase support is conditional on a random
phase origin, which can be compromised by seasonal aliases.

### Leads in the unaltered measurements and the shuffle

A dash in the tail column means insufficient counts or no positive
rank excess. Later support uses the exact fraction, before rounding.

| Data | Gaia DR2 source | Passes screen | Days | First mask size | Later mask size | Tail | Support |
|---|---|:---:|---:|---:|---:|---:|:---:|
| Observed | `1621838406122355072` | No | 0.0208338953 | 578 | 1129 | 0.339756 | No |

## Where initial cuts remove sources

Cumulative counts from 64 through the minimum sampling
requirement, variance ratio ≥ 1.5, positive skew and at least five
faint measurements. The final column counts multiple **global**
maximum periods, including ties across bands, over all searches.

| Data | Eligible | Variance | Skew | Faint epochs | Tied peaks |
|---|---:|---:|---:|---:|---:|
| Observed | 64 | 20 | 9 | 7 | 27 |
| Shuffled | 64 | 20 | 9 | 7 | 25 |
| 2× | 64 | 32 | 22 | 17 | 23 |
| 4× | 64 | 48 | 42 | 39 | 21 |
| 8× | 64 | 61 | 54 | 51 | 24 |
| 4× with limit | 63 | 43 | 36 | 33 | 21 |

### Rejected first peaks

These failure reasons can overlap. Duration exceeds half a period,
the fitted period lies within a veto interval around 0.02 or 0.1 days,
or fewer than five observations fall in the fitted transit window.

| Data | Any rejection | Duration | Veto | Membership |
|---|---:|---:|---:|---:|
| Observed | 63 | 62 | 0 | 1 |
| Shuffled | 64 | 63 | 0 | 1 |
| 2× | 53 | 52 | 0 | 1 |
| 4× | 39 | 38 | 0 | 1 |
| 8× | 19 | 16 | 1 | 2 |
| 4× with limit | 39 | 38 | 0 | 1 |

## Which signals have enough coverage?

The first four rows split by injected period band and duration.
The last three split the same sources by the number of discovery
exposures touched by the injected eclipse, counting even partial
overlap before any magnitude limit. Each cell gives **screened
recoveries / full recoveries / full recoveries with later support**.

| Assigned group or exposures | Stars | 2× | 4× | 8× | 4× with limit |
|---|---:|---:|---:|---:|---:|
| short 54 s | 16 | 0 / 2 / 0 | 7 / 7 / 0 | 13 / 13 / 0 | 5 / 5 / 0 |
| short 108 s | 16 | 5 / 7 / 0 | 12 / 12 / 0 | 16 / 16 / 0 | 12 / 12 / 0 |
| long 54 s | 16 | 0 / 0 / 0 | 0 / 2 / 1 | 4 / 4 / 0 | 0 / 2 / 1 |
| long 108 s | 16 | 0 / 0 / 0 | 0 / 0 / 0 | 2 / 3 / 1 | 0 / 0 / 0 |
| 0–4 | 11 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| 5–9 | 9 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| 10+ | 44 | 5 / 9 / 0 | 19 / 21 / 1 | 35 / 36 / 1 | 17 / 19 / 1 |

## What if faint eclipses go undetected?

The hard cutoff at 4× removes 265 discovery and
669 later measurements. These are affected
exposures fainter than the reported limiting magnitude after
injection. This is a sensitivity test. It assumes a sharp detection
threshold and unchanged measurement errors.

Changes relative to the same star in the ordinary 4× injection.
Parentheses list zero-based source indices in [the sample](selection.json).

| Outcome | Lost | Gained |
|---|---:|---:|
| Eligible | 1 (36) | 0 |
| Passed screen | 6 (4, 21, 22, 36, 47, 53) | 0 |
| Recovered | 2 (9, 53) | 0 |
| Recovered after screening | 2 (9, 53) | 0 |
| Recovered with later support | 0 | 0 |

## What do the extra searches cost?

Sum recorded minutes for the same star and scenario across the
relevant visits. The screened and full strategies reuse the same
measurement for common stars. Additional is the cost of sources
that were eligible but failed at least one initial gate.
Each cell shows **CPU / elapsed minutes**. The sums include grid
and model construction, both scope entries, searches, candidate
and mask extraction and both restorations. They exclude I/O,
simulation, verification and follow-up. The public Rastropy
scope includes every fallback. These single visits give costs
for the recorded sample, without stable speedup estimates.

| Data | Policy | Searches | Periods | Astropy min | Rastropy min |
|---|---|---:|---:|---:|---:|
| Observed | Screened | 7 | 81,684,671 | 38.37 / 38.38 | 5.53 / 5.53 |
| Observed | Full | 64 | 790,775,640 | 356.90 / 356.95 | 50.20 / 50.21 |
| Observed | Additional | 57 | 709,090,969 | 318.53 / 318.57 | 44.67 / 44.68 |
| Shuffled | Screened | 7 | 81,684,671 | 38.66 / 38.66 | 5.51 / 5.51 |
| Shuffled | Full | 64 | 790,775,640 | 356.79 / 356.84 | 54.84 / 54.85 |
| Shuffled | Additional | 57 | 709,090,969 | 318.13 / 318.17 | 49.33 / 49.34 |
| 2× | Screened | 17 | 209,620,696 | 95.76 / 95.78 | 13.13 / 13.13 |
| 2× | Full | 64 | 790,775,640 | 356.50 / 356.55 | 49.24 / 49.25 |
| 2× | Additional | 47 | 581,154,944 | 260.74 / 260.77 | 36.12 / 36.12 |
| 4× | Screened | 39 | 483,842,560 | 216.01 / 216.04 | 28.59 / 28.60 |
| 4× | Full | 64 | 790,775,640 | 353.97 / 354.02 | 47.55 / 47.56 |
| 4× | Additional | 25 | 306,933,080 | 137.96 / 137.98 | 18.96 / 18.96 |
| 8× | Screened | 51 | 630,790,753 | 278.68 / 278.72 | 36.26 / 36.27 |
| 8× | Full | 64 | 790,775,640 | 349.14 / 349.19 | 45.74 / 45.75 |
| 8× | Additional | 13 | 159,984,887 | 70.46 / 70.47 | 9.48 / 9.48 |
| 4× with limit | Screened | 33 | 408,382,116 | 185.49 / 185.52 | 24.88 / 24.88 |
| 4× with limit | Full | 63 | 777,329,431 | 349.86 / 349.91 | 47.26 / 47.26 |
| 4× with limit | Additional | 30 | 368,947,315 | 164.37 / 164.39 | 22.38 / 22.38 |

### Largest measured process

Peak resident memory in MiB across full searches. Includes
preparation, allocation and verification of complete results
and tied masks. This can exceed the memory needed just to fit.

| Data | Astropy | Rastropy |
|---|---:|---:|
| Observed | 1048.2 | 1055.7 |
| Shuffled | 1462.2 | 1459.0 |
| 2× | 1049.0 | 1055.8 |
| 4× | 1047.1 | 1055.7 |
| 8× | 1048.3 | 1055.5 |
| 4× with limit | 1048.2 | 1055.9 |

## Where did Rust run?

The original native-only attempt produced 378 paired records
including 754 complete band comparisons. It did not
complete the registered experiment. The [amendment](completion/README.md)
retains those records and uses 6 new pairs
for the missing scenarios (12 bands).
There are 0 unpaired visits excluded from all costs.

Across 383 matched two-band searches, the scope used
Rust on 759 bands (4,708,378,799 periods)
and Astropy on 7 (22,828,832
periods). There were 14,528 individual no-fit trials.
The original Astropy call has undefined values in six fields on
those trials. The comparison preserves each period, power and
no-fit index, and checks only the defined values of the other fields.
No result from delegation is evidence about the Rust arithmetic.

| Data | Rust bands | Delegated bands | Periods sent to Astropy | No-fit trials |
|---|---:|---:|---:|---:|
| Observed | 127 | 1 | 1,902,403 | 2,398 |
| Shuffled | 126 | 2 | 13,316,817 | 2,527 |
| 2× | 127 | 1 | 1,902,403 | 2,399 |
| 4× | 127 | 1 | 1,902,403 | 2,399 |
| 8× | 127 | 1 | 1,902,403 | 2,406 |
| 4× with limit | 125 | 1 | 1,902,403 | 2,399 |

## Recorded jobs

The [index](records.json) and [interruption record](completion/interrupted.json)
pin the digests. Each job used a single logical CPU. No pair
combines a clock from one job with a clock from another.

| File | Pairs | Eligible | Hosted job |
|---|---:|---:|---|
| [Group 00](cohort00.json) | 24 | 24 | [156341694652](https://github.com/BowangLan/rastropy/actions/runs/50666811563/job/156341694652) |
| [Group 01](cohort01.json) | 24 | 24 | [156341694655](https://github.com/BowangLan/rastropy/actions/runs/50666811563/job/156341694655) |
| [Group 02](cohort02.json) | 24 | 24 | [156341694579](https://github.com/BowangLan/rastropy/actions/runs/50666811563/job/156341694579) |
| [Group 03](cohort03.json) | 24 | 24 | [156341694547](https://github.com/BowangLan/rastropy/actions/runs/50666811563/job/156341694547) |
| [Group 05](cohort05.json) | 24 | 24 | [156341694663](https://github.com/BowangLan/rastropy/actions/runs/50666811563/job/156341694663) |
| [Group 06](cohort06.json) | 24 | 24 | [156341694633](https://github.com/BowangLan/rastropy/actions/runs/50666811563/job/156341694633) |
| [Group 07](cohort07.json) | 24 | 24 | [156341694497](https://github.com/BowangLan/rastropy/actions/runs/50666811563/job/156341694497) |
| [Group 08](cohort08.json) | 24 | 24 | [156341694539](https://github.com/BowangLan/rastropy/actions/runs/50666811563/job/156341694539) |
| [Group 09](cohort09.json) | 24 | 23 | [156341694602](https://github.com/BowangLan/rastropy/actions/runs/50666811563/job/156341694602) |
| [Group 10](cohort10.json) | 24 | 24 | [156341694552](https://github.com/BowangLan/rastropy/actions/runs/50666811563/job/156341694552) |
| [Group 11](cohort11.json) | 24 | 24 | [156341694600](https://github.com/BowangLan/rastropy/actions/runs/50666811563/job/156341694600) |
| [Group 12](cohort12.json) | 24 | 24 | [156341694748](https://github.com/BowangLan/rastropy/actions/runs/50666811563/job/156341694748) |
| [Group 13](cohort13.json) | 24 | 24 | [156341694573](https://github.com/BowangLan/rastropy/actions/runs/50666811563/job/156341694573) |
| [Group 14](cohort14.json) | 24 | 24 | [156341694599](https://github.com/BowangLan/rastropy/actions/runs/50666811563/job/156341694599) |
| [Group 15](cohort15.json) | 24 | 24 | [156341694681](https://github.com/BowangLan/rastropy/actions/runs/50666811563/job/156341694681) |
| [Group 04 prefix](completion/cohort04.jsonl) | 18 | 18 | [156341694304](https://github.com/BowangLan/rastropy/actions/runs/50666811563/job/156341694304) |
| [Source 19 completion](finish19.json) | 6 | 6 | [156407657590](https://github.com/BowangLan/rastropy/actions/runs/50687751547/job/156407657590) |
