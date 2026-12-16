# Cosmological model construction

Measured [1829c0e](https://github.com/BowangLan/rastropy/commit/1829c0e35a4ef49107c7edc07e9f2740311b202b). Each job used one logical CPU. The [method](METHOD.md) defines
the tasks, timed regions, controls and decision thresholds.

| Job | CPU model | Records |
|---|---|---|
| lens | AMD EPYC 7763 64-Core Processor | [36 processes](lens.json) |
| desi | AMD EPYC 9V74 80-Core Processor | [36 processes](desi.json) |
| all | Intel(R) Xeon(R) 6973P-C | [2 processes](all.json) |

## Paired comparisons

Eight measured rounds follow the unscored correctness round. Ratios above
one favor the denominator. Each 95% interval resamples complete rounds.
Stock and control both use unmodified Astropy. Previous reuses CGS units.
Current accelerates construction. Both scoped notebook arms also batch
the distance integrals inside lenstronomy.

| Case | Comparison | Median | 95% interval | Decision |
|---|---|---:|---:|---|
| notebook | stock / current | 6.241× | 6.211–6.403 | Gain |
| notebook | stock / previous | 5.139× | 5.089–5.228 | Gain |
| notebook | previous / current | 1.212× | 1.206–1.235 | Gain |
| notebook | stock / control | 0.990× | 0.976–0.999 | Stable |
| medium | stock / current | 103.388× | 102.764–105.417 | At least 100× |
| medium | stock / previous | 23.865× | 23.042–24.123 | Gain |
| medium | previous / current | 4.369× | 4.287–4.459 | Gain |
| medium | stock / control | 1.001× | 0.993–1.018 | Stable |
| large | stock / current | 207.736× | 206.693–208.492 | At least 100× |
| large | stock / previous | 26.143× | 25.740–26.951 | Gain |
| large | previous / current | 7.907× | 7.804–8.064 | Gain |
| large | stock / control | 0.998× | 0.992–1.005 | Stable |
| super | stock / current | 229.484× | 228.360–230.481 | At least 100× |
| super | stock / previous | 26.876× | 26.010–27.311 | Gain |
| super | previous / current | 8.557× | 8.414–8.823 | Gain |
| super | stock / control | 0.997× | 0.992–1.001 | Stable |

## Process costs

Wall and process CPU times are medians in seconds. RSS is the largest
process high water mark during the measured rounds, in MiB. Later DESI
cases include the high water marks from earlier cases. Process peaks
do not isolate the incremental cost of model construction.

| Case | Arm | Wall | CPU | RSS |
|---|---|---:|---:|---:|
| notebook | stock | 256.580677 | 256.528955 | 339.6 |
| notebook | control | 258.853649 | 258.802975 | 339.4 |
| notebook | previous | 49.924549 | 49.915075 | 335.5 |
| notebook | current | 41.181427 | 41.170558 | 335.7 |
| medium | stock | 1.839381 | 1.839274 | 288.2 |
| medium | control | 1.842777 | 1.842656 | 288.2 |
| medium | previous | 0.077559 | 0.077561 | 288.2 |
| medium | current | 0.017795 | 0.017800 | 288.2 |
| large | stock | 14.810032 | 14.808959 | 288.2 |
| large | control | 14.831051 | 14.830067 | 288.2 |
| large | previous | 0.565771 | 0.565754 | 288.2 |
| large | current | 0.071148 | 0.071143 | 288.2 |
| super | stock | 118.287356 | 118.270996 | 288.2 |
| super | control | 118.746950 | 118.730813 | 288.2 |
| super | previous | 4.406839 | 4.406550 | 288.2 |
| super | current | 0.515236 | 0.515197 | 288.2 |

## Lensing phases

Median phase times in seconds need not sum to the total median.

| Arm | Mock lenses | Posterior sampling | Figure and scope exit |
|---|---:|---:|---:|
| stock | 0.0138 | 256.4169 | 0.1498 |
| control | 0.0138 | 258.6938 | 0.1463 |
| previous | 0.0187 | 49.7565 | 0.1498 |
| current | 0.0206 | 41.0130 | 0.1468 |

All four correctness runs agreed on 17,939 models and grids.
All notebook runs agreed on the recorded observations, including the
10,000 × 2 posterior, log probabilities and image.

## DESI chain

All density columns and weighted quantiles matched both Astropy and
the [scalar recomputation](chain-science.json). The NumPy column gives
the median of 32 additional vectorized calculations per timed prefix,
in milliseconds. These skip the cosmology objects and run immediately
after the corresponding task. They serve as algorithmic context only.
The complete chain was checked once per implementation with dispatch
observation and has no timing decision.

| Case | Rows | Weight | NumPy ms | Median matter density (g/cm³) |
|---|---:|---:|---:|---:|
| medium | 256 | 1,152 | 0.0315 | 2.557681e-30 |
| large | 2,048 | 7,260 | 0.0771 | 2.61772e-30 |
| super | 16,384 | 65,444 | 0.5868 | 2.615e-30 |
| complete | 215,280 | 882,889 | — | 2.614194e-30 |
