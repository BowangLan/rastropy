# CCDProc guide and Palomar arithmetic

Measurements at [71f8cc0](https://github.com/BowangLan/rastropy/commit/71f8cc06c238b16734caa41d70935e3d0f72899c) · Previous build from `1fc6512`

[Method](METHOD.md) · [Charts](README.md) · [Parity limits](PROOF.md)

Times are medians of per-batch means in milliseconds per call. Each
ratio is the median of paired ratios over complete rounds with a 95%
percentile bootstrap interval. Both stock processes run without Rastropy.
Both Rastropy builds enable the same scopes per case. Comparisons are
within a row. The full CCDProc guide is the sole project measurement.

## Complete guide

| Case | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| CCDProc guide | 32 | 90.263 | 90.066 | 24.656 | 24.361 | 3.707× [3.684, 3.716] | 1.013× [1.011, 1.016] | 1.002× [1.001, 1.005] | Faster | Inconclusive |

## Gain correction

| Case | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| Medium · gain | 16 | 1.793 | 1.741 | 2.206 | 1.543 | 1.158× [1.129, 1.181] | 1.432× [1.416, 1.449] | 1.036× [1.000, 1.049] | Faster | Faster |
| Large · gain | 12 | 12.481 | 12.623 | 14.119 | 9.702 | 1.298× [1.265, 1.306] | 1.457× [1.434, 1.487] | 0.992× [0.984, 1.005] | Faster | Faster |
| Super · gain | 8 | 45.904 | 45.959 | 51.243 | 38.795 | 1.184× [1.168, 1.193] | 1.321× [1.306, 1.333] | 0.999× [0.990, 1.009] | Faster | Faster |

## Background subtraction

| Case | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| Medium · background | 16 | 0.987 | 0.975 | 1.404 | 1.029 | 0.958× [0.950, 0.968] | 1.363× [1.360, 1.373] | 1.009× [1.005, 1.017] | Inconclusive | Faster |
| Large · background | 12 | 9.254 | 9.214 | 10.867 | 6.005 | 1.547× [1.536, 1.566] | 1.801× [1.786, 1.831] | 1.005× [0.991, 1.021] | Faster | Faster |
| Super · background | 8 | 32.092 | 32.185 | 37.185 | 22.540 | 1.420× [1.410, 1.426] | 1.640× [1.639, 1.670] | 0.998× [0.985, 1.009] | Faster | Faster |

## Peak memory

Cumulative worker high-water marks in MiB, including warmup, setup and
correctness checks. Later measurements may include earlier allocations.
Each size uses a separate public runner.

| Raw data | CPU | Stock | Control | Previous | Current |
|---|---|---:|---:|---:|---:|
| [guide](guide.json) | AMD EPYC 9V74 80-Core Processor | 129.0 | 129.0 | 132.6 | 132.3 |
| [medium](medium.json) | INTEL(R) XEON(R) PLATINUM 8573C | 160.8 | 160.7 | 160.8 | 160.7 |
| [large](large.json) | AMD EPYC 9V45 96-Core Processor | 297.6 | 297.9 | 299.9 | 299.9 |
| [super](super.json) | AMD EPYC 9V74 80-Core Processor | 733.2 | 733.0 | 735.3 | 735.6 |
