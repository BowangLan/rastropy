# ZTF catalogue matching with fresh and cached trees

Measurements at [f415772](https://github.com/BowangLan/rastropy/commit/f415772875c013cda715fa683ffda30f2cdf3a80) · Previous build from `a02e27e`

[Method](METHOD.md) · [Interactive results](results.html) · [Parity limits](PROOF.md)

Times are medians of per-batch means in milliseconds per call. Each
ratio is the median of paired ratios over complete rounds with a 95%
percentile bootstrap interval. Both stock processes run without Rastropy.
Both Rastropy builds enable the geometry scope. Comparisons are
within a row. These cases have no additional project weight.

## Match and measure

| Case | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| Medium · match and measure | 16 | 47.767 | 48.149 | 49.296 | 33.190 | 1.446× [1.434, 1.457] | 1.490× [1.480, 1.497] | 0.990× [0.986, 1.004] | Faster | Faster |
| Large · match and measure | 12 | 510.816 | 512.292 | 490.904 | 338.031 | 1.511× [1.505, 1.519] | 1.452× [1.449, 1.458] | 0.999× [0.995, 1.000] | Faster | Faster |
| Super · match and measure | 8 | 2,535.505 | 2,539.422 | 2,662.113 | 1,713.423 | 1.481× [1.473, 1.493] | 1.554× [1.550, 1.558] | 0.999× [0.997, 1.006] | Faster | Faster |

## Fresh tree

| Case | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| Medium · fresh tree | 16 | 37.871 | 38.161 | 40.676 | 24.375 | 1.557× [1.542, 1.568] | 1.669× [1.664, 1.673] | 0.989× [0.985, 0.995] | Faster | Faster |
| Large · fresh tree | 12 | 419.509 | 420.012 | 433.046 | 279.067 | 1.501× [1.496, 1.511] | 1.550× [1.546, 1.555] | 0.998× [0.991, 1.001] | Faster | Faster |
| Super · fresh tree | 8 | 2,056.788 | 2,053.043 | 2,350.986 | 1,390.065 | 1.479× [1.458, 1.483] | 1.688× [1.658, 1.707] | 1.000× [0.999, 1.004] | Faster | Faster |

## Cached tree

| Case | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| Medium · cached tree | 16 | 33.628 | 34.104 | 35.197 | 32.102 | 1.050× [1.038, 1.052] | 1.095× [1.090, 1.101] | 0.983× [0.979, 0.993] | Inconclusive | Faster |
| Large · cached tree | 12 | 349.962 | 348.746 | 359.401 | 350.523 | 0.998× [0.996, 1.000] | 1.026× [1.022, 1.027] | 1.003× [1.000, 1.006] | Inconclusive | Inconclusive |
| Super · cached tree | 8 | 1,693.630 | 1,687.697 | 1,963.061 | 1,692.548 | 1.001× [0.997, 1.002] | 1.159× [1.156, 1.170] | 1.004× [1.002, 1.006] | Inconclusive | Faster |

## Peak memory

Cumulative worker high-water marks in MiB, including warmup, setup and
correctness checks. Later measurements may include earlier allocations.
Each size uses a separate public runner.

| Raw data | CPU | Stock | Control | Previous | Current |
|---|---|---:|---:|---:|---:|
| [medium](medium.json) | INTEL(R) XEON(R) PLATINUM 8573C | 115.0 | 114.8 | 117.6 | 118.2 |
| [large](large.json) | AMD EPYC 9V74 80-Core Processor | 294.9 | 294.4 | 298.5 | 298.0 |
| [super](super.json) | AMD EPYC 9V74 80-Core Processor | 989.7 | 989.6 | 992.4 | 992.7 |
