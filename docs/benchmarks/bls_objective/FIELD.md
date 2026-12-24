# Comparing two eclipse scores on 64 Gaia positions

[Study plan](METHOD.md) · [Charts](README.md) · [Paired changes](field-pairs.csv) · [Fits and later tests](field-outcomes.csv) · [All process costs](field-visits.csv) · [Job records](gaia-digests.json)

The two scores rank exactly the same trial boxes with equal weights. The injected depths use each source’s median magnitude error. We use the first maximum and require every post-search cut. A match is within one grid step in frequency at the winning band’s spacing. On unaltered and shuffled photometry we count every surviving candidate for review.

<picture>
  <source media="(max-width: 640px)" srcset="recovery-mobile.svg">
  <img src="recovery.svg" alt="At four times the reference depth scale, likelihood recovered 21 and SNR recovered 32 of 64 injected eclipses.">
</picture>

[Download the offline chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/bls_objective/survey.html) and open it locally. Select any source to follow it from the original photometry through all four injections and the shuffle. Switch the screen on or off. The time panel keeps every eligible search.

## Recovery and review

The arrow goes from likelihood to depth signal-to-noise (SNR). SNR only is a gain and likelihood only is a loss. **4× without a screen** is the primary comparison. The rows by assigned injection band use 32 positions each. All other rows keep 64, including every source excluded by a screen or detection limit.

| Data | Selection | Searched | Counts | Both | SNR only | Likelihood only | Neither | Change in percentage points [95% interval] |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 4× | No screen | 64 / 64 | 21 → 32 | 21 | 11 | 0 | 32 | +17.19 [+7.81, +26.56] |
| 2× | No screen | 64 / 64 | 9 → 23 | 9 | 14 | 0 | 41 | +21.88 [+12.50, +32.81] |
| 8× | No screen | 64 / 64 | 36 → 39 | 35 | 4 | 1 | 24 | +4.69 [-1.56, +12.50] |
| 4× with limit | No screen | 63 / 64 | 19 → 30 | 19 | 11 | 0 | 34 | +17.19 [+7.81, +26.56] |
| Unaltered | No screen | 64 / 64 | 1 → 44 | 1 | 43 | 0 | 20 | — |
| Shuffled | No screen | 64 / 64 | 0 → 44 | 0 | 44 | 0 | 20 | — |
| 4× | Screen | 39 / 64 | 19 → 29 | 19 | 10 | 0 | 35 | +15.62 [+7.81, +25.00] |
| 2× | Screen | 17 / 64 | 5 → 10 | 5 | 5 | 0 | 54 | +7.81 [+1.56, +14.06] |
| 8× | Screen | 51 / 64 | 35 → 38 | 34 | 4 | 1 | 25 | +4.69 [-1.56, +12.50] |
| 4× with limit | Screen | 33 / 64 | 17 → 25 | 17 | 8 | 0 | 39 | +12.50 [+4.69, +20.31] |
| Unaltered | Screen | 7 / 64 | 0 → 5 | 0 | 5 | 0 | 59 | — |
| Shuffled | Screen | 7 / 64 | 0 → 4 | 0 | 4 | 0 | 60 | — |
| 4× | Short band | 32 / 32 | 19 → 29 | 19 | 10 | 0 | 3 | — |
| 4× | Long band | 32 / 32 | 2 → 3 | 2 | 1 | 0 | 29 | — |

The intervals use the same 10,000 paired resamples of the 64 positions. They describe variation in this set with these assigned signals. The same positions and observations recur across rows. One within-filter shuffle per source cannot measure a population false-alarm rate.

## What happened to the first peak?

This table uses every eligible light curve. The four numbers in the third column count direct first matches, direct matches found only among other equal maxima, half-period matches and double-period matches, before cuts. Only the first kind can earn recovery credit. Too wide means more than half an orbit, veto means near 0.02 or 0.1 days and sparse means fewer than five observations in the box. A peak may fail several cuts.

| Data | Score | Direct / tie only / half / double | Too wide | Veto | Sparse | Pass cuts | Counted | Test possible | Later support |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 4× | Likelihood | 21 / 1 / 0 / 0 | 38 | 0 | 1 | 25 | 21 | 9 | 1 |
| 4× | Depth SNR | 33 / 4 / 0 / 0 | 2 | 1 | 1 | 60 | 32 | 11 | 2 |
| 2× | Likelihood | 9 / 1 / 0 / 0 | 52 | 0 | 1 | 11 | 9 | 8 | 0 |
| 2× | Depth SNR | 23 / 1 / 0 / 0 | 4 | 2 | 2 | 56 | 23 | 12 | 0 |
| 8× | Likelihood | 37 / 9 / 0 / 1 | 16 | 1 | 2 | 45 | 36 | 14 | 1 |
| 8× | Depth SNR | 40 / 12 / 0 / 1 | 2 | 2 | 9 | 52 | 39 | 16 | 1 |
| 4× with limit | Likelihood | 19 / 1 / 0 / 0 | 38 | 0 | 1 | 24 | 19 | 10 | 1 |
| 4× with limit | Depth SNR | 31 / 4 / 0 / 0 | 2 | 2 | 1 | 58 | 30 | 11 | 2 |
| Unaltered | Likelihood | — | 62 | 0 | 1 | 1 | 1 | 1 | 0 |
| Unaltered | Depth SNR | — | 10 | 2 | 8 | 44 | 44 | 18 | 0 |
| Shuffled | Likelihood | — | 63 | 0 | 1 | 0 | 0 | 0 | 0 |
| Shuffled | Depth SNR | — | 3 | 3 | 14 | 44 | 44 | 18 | 0 |

The last three columns start with recovered injections or control leads. The fixed-phase test on 54,190 later measurements requires a one-sided tail at most 1/1,280. Some observing dates make this impossible even if the box separates all in-eclipse and out-of-eclipse measurements. See [the test](../phase_coverage.py) and [the inputs](../eclipse_selection/METHOD.md). These later observations have also been used in earlier comparisons.

## Astropy and Rastropy on depth SNR

All times below are **minutes**. Each side gets one fresh process per position and scenario, with the same objective and inputs. Times include period grids and both searches, including fallback. Reading the data and verification are outside the clock. Memory is the largest process RSS in MiB including verification. Elapsed totals sum individual intervals on several hosts. Single visits provide no estimate of repeatability.

| Data | Eligible | Astropy CPU | Rastropy CPU | Astropy elapsed | Rastropy elapsed | Astropy MiB | Rastropy MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| 4× | 64 | 696.16 | 32.38 | 696.26 | 32.39 | 1,075.5 | 1,088.0 |
| 2× | 64 | 697.23 | 32.63 | 697.32 | 32.64 | 1,075.3 | 1,088.0 |
| 8× | 64 | 693.38 | 31.96 | 693.47 | 31.97 | 1,075.4 | 1,088.0 |
| 4× with limit | 63 | 687.65 | 31.98 | 687.75 | 31.98 | 1,075.4 | 1,088.0 |
| Unaltered | 64 | 698.21 | 32.77 | 698.30 | 32.78 | 1,075.5 | 1,088.0 |
| Shuffled | 64 | 697.66 | 45.02 | 697.76 | 45.03 | 1,469.7 | 1,472.0 |
| **All cases** | 383 | 4,170.28 | 206.74 | 4,170.87 | 206.78 | 1,469.7 | 1,472.0 |

The [22 jobs](https://github.com/BowangLan/rastropy/actions/runs/50730249095) at [`755b9ec`](https://github.com/BowangLan/rastropy/tree/755b9ec0f39d075112bafef047ff6d246664f161) recorded 768 visits and 4,731,207,631 periods per implementation. 759 bands took the Rust path. 7 went back to Astropy for 14,528 undefined trial fits. The original fast routine leaves six companion fields undefined at these positions. We require the same positions, periods and negative-infinite powers there and compare all eight arrays elsewhere. The independent check includes 10,570,814 equal band maxima, every no-fit period and all winning masks. This is empirical agreement on the recorded inputs. [Numerical scope](../snr_screen/PROOF.md)

Rebuild the period axes, refit recorded peaks and undefined trials with Astropy and regenerate every report in memory. Run from a full checkout.

```sh
uv run --locked python -m docs.benchmarks.bls_objective.fields --git --grids --refit --check
```
