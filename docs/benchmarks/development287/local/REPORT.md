# CCD spatial filtering and reduction

Local measurements at 921217ec3d5f6f1552f937dec787c952e6bc4912 against a652d3306e416748dc41821b02c20bf025d2ce24.

Times are medians of per-batch means in milliseconds per call. Each
ratio is the median of paired ratios over complete rounds with a 95%
percentile bootstrap interval. Both stock processes run without Rastropy.
Both Rastropy builds enable the same two scopes. Comparisons are
within a row. The full CCDProc guide is the sole project measurement.

## Complete reductions

| Case | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| CCDProc guide | 32 | 166.991 | 167.634 | 57.728 | 53.384 | 3.168× [2.800, 3.259] | 1.038× [0.960, 1.093] | 1.010× [0.948, 1.094] | Unstable control | Unstable control |
| Medium · full reduction | 16 | 1,323.834 | 1,351.090 | 76.763 | 63.735 | 21.142× [19.905, 21.757] | 1.205× [1.081, 1.383] | 0.987× [0.924, 1.085] | Unstable control | Unstable control |

## 11 × 11 median only

| Case | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| Medium · 11 × 11 median | 16 | 629.098 | 614.666 | 25.010 | 13.257 | 48.890× [43.788, 51.816] | 1.949× [1.809, 2.028] | 1.028× [1.010, 1.072] | Unstable control | Unstable control |

## 15 × 15 median only

| Case | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| Medium · 15 × 15 median | 16 | 1,154.637 | 1,124.914 | 30.882 | 13.887 | 82.012× [75.539, 88.731] | 2.225× [2.095, 2.438] | 1.002× [0.967, 1.053] | Unstable control | Unstable control |

## Peak memory

Cumulative worker high-water marks in MiB, including warmup, setup and
correctness checks. Later measurements may include earlier allocations.
Each size runs independent workers. Compare times within each row.

| Raw data | CPU | Stock | Control | Previous | Current |
|---|---|---:|---:|---:|---:|
| [guide](guide.json) | AMD EPYC Processor (with IBPB) | 112.0 | 112.5 | 115.4 | 116.0 |
| [medium](medium.json) | AMD EPYC Processor (with IBPB) | 147.5 | 147.5 | 147.6 | 147.5 |
