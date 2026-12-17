# CCD detector noise and reduction

Measurements at [9c42cbe](https://github.com/BowangLan/rastropy/commit/9c42cbefb6ba90a27dfed5aeaad09464321efd3b) · Previous build from `be2e3f8`

[Method](METHOD.md) · [Interactive results](results.html) · [Parity limits](PROOF.md)

Times are medians of per-batch means in milliseconds per call. Each
ratio is the median of paired ratios over complete rounds with a 95%
percentile bootstrap interval. Both stock processes run without Rastropy.
Both Rastropy builds enable the same two scopes. Comparisons are
within a row. The full CCDProc guide is the sole project measurement.

## Complete reductions

| Case | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| CCDProc guide | 32 | 90.743 | 91.294 | 25.232 | 25.536 | 3.550× [3.495, 3.583] | 0.995× [0.960, 1.002] | 0.995× [0.992, 0.998] | Faster | Inconclusive |
| Medium · full reduction | 16 | 919.834 | 918.140 | 24.531 | 24.530 | 37.376× [36.832, 37.647] | 0.997× [0.983, 1.005] | 1.001× [0.999, 1.003] | Faster | Inconclusive |
| Large · full reduction | 12 | 8,121.464 | 8,128.413 | 153.178 | 143.678 | 56.535× [55.921, 56.635] | 1.063× [1.053, 1.073] | 0.999× [0.994, 1.000] | Faster | Faster |
| Super · full reduction | 8 | 29,122.807 | 29,125.857 | 682.193 | 634.084 | 46.009× [45.830, 46.116] | 1.075× [1.056, 1.089] | 1.000× [0.999, 1.005] | Faster | Faster |

## Isolated deviation estimation

| Case | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| Medium · deviation only | 16 | 2.233 | 2.201 | 3.239 | 3.171 | 0.705× [0.695, 0.716] | 1.026× [1.010, 1.031] | 1.008× [0.998, 1.040] | Regression | Inconclusive |
| Large · deviation only | 12 | 16.586 | 17.710 | 17.602 | 15.058 | 1.099× [1.096, 1.112] | 1.176× [1.163, 1.189] | 0.939× [0.919, 0.956] | Unstable control | Unstable control |
| Super · deviation only | 8 | 49.011 | 48.778 | 49.957 | 43.711 | 1.122× [1.110, 1.129] | 1.144× [1.122, 1.158] | 1.002× [0.991, 1.009] | Faster | Faster |

## Peak memory

Cumulative worker high-water marks in MiB, including warmup, setup and
correctness checks. Later measurements may include earlier allocations.
Each size uses a separate public runner.

| Raw data | CPU | Stock | Control | Previous | Current |
|---|---|---:|---:|---:|---:|
| [guide](guide.json) | AMD EPYC 9V74 80-Core Processor | 124.7 | 124.6 | 127.9 | 127.8 |
| [medium](medium.json) | INTEL(R) XEON(R) PLATINUM 8573C | 160.1 | 160.1 | 160.1 | 160.1 |
| [large](large.json) | AMD EPYC 7763 64-Core Processor | 404.4 | 404.6 | 399.5 | 399.0 |
| [super](super.json) | AMD EPYC 7763 64-Core Processor | 1,129.7 | 1,129.5 | 1,133.4 | 1,132.9 |
