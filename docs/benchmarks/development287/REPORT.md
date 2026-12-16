# CCD spatial filtering and reduction

Confirmation at 921217e · [Reason for repeating](REPLAY.md)

[Method](METHOD.md) · [Interactive results](results.html) · [Parity limits](PROOF.md)

Times are medians of per-batch means in milliseconds per call. Each
ratio is the median of paired ratios over complete rounds with a 95%
percentile bootstrap interval. Both stock processes run without Rastropy.
Both Rastropy builds enable the same two scopes. Comparisons are
within a row. The full CCDProc guide is the sole project measurement.

## Complete reductions

| Case | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| CCDProc guide | 32 | 106.291 | 106.325 | 30.230 | 30.257 | 3.513× [3.487, 3.531] | 1.000× [0.996, 1.005] | 0.998× [0.997, 1.000] | Faster | Inconclusive |
| Medium · full reduction | 16 | 917.930 | 917.701 | 32.169 | 24.469 | 37.466× [37.234, 37.645] | 1.308× [1.297, 1.322] | 1.000× [1.000, 1.002] | Faster | Faster |
| Large · full reduction | 12 | 7,001.208 | 7,002.374 | 179.918 | 131.007 | 53.497× [52.708, 54.288] | 1.378× [1.365, 1.395] | 1.000× [0.999, 1.001] | Faster | Faster |
| Super · full reduction | 8 | 29,169.497 | 29,145.126 | 849.519 | 680.392 | 42.865× [42.131, 43.693] | 1.240× [1.227, 1.280] | 1.001× [1.000, 1.001] | Faster | Faster |

## 11 × 11 median only

| Case | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| Medium · 11 × 11 median | 16 | 448.332 | 448.468 | 14.290 | 6.906 | 65.010× [64.392, 65.719] | 2.067× [2.058, 2.099] | 1.000× [0.999, 1.002] | Faster | Faster |
| Large · 11 × 11 median | 12 | 3,453.859 | 3,455.141 | 93.302 | 44.554 | 77.555× [77.365, 77.909] | 2.096× [2.083, 2.113] | 1.000× [0.999, 1.000] | Faster | Faster |
| Super · 11 × 11 median | 8 | 14,317.234 | 14,306.516 | 371.905 | 197.545 | 72.494× [69.238, 73.764] | 1.889× [1.802, 1.927] | 1.001× [0.998, 1.001] | Faster | Faster |

## 15 × 15 median only

| Case | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| Medium · 15 × 15 median | 16 | 789.424 | 789.916 | 18.067 | 7.434 | 106.113× [105.647, 107.250] | 2.430× [2.422, 2.465] | 0.999× [0.998, 1.002] | Faster | Faster |
| Large · 15 × 15 median | 12 | 6,112.590 | 6,110.160 | 120.102 | 47.923 | 127.543× [124.248, 128.713] | 2.502× [2.438, 2.533] | 1.000× [1.000, 1.002] | Faster | Faster |
| Super · 15 × 15 median | 8 | 25,306.897 | 25,305.889 | 481.696 | 208.376 | 121.428× [119.682, 122.220] | 2.311× [2.274, 2.330] | 1.000× [0.999, 1.001] | Faster | Faster |

## Peak memory

Cumulative worker high-water marks in MiB, including warmup, setup and
correctness checks. Later measurements may include earlier allocations.
Each size uses a separate public runner.

| Raw data | CPU | Stock | Control | Previous | Current |
|---|---|---:|---:|---:|---:|
| [guide](guide.json) | AMD EPYC 7763 64-Core Processor | 126.3 | 126.3 | 129.6 | 129.5 |
| [medium](medium.json) | INTEL(R) XEON(R) PLATINUM 8573C | 158.2 | 158.2 | 157.9 | 158.2 |
| [large](large.json) | AMD EPYC 9V74 80-Core Processor | 404.3 | 404.6 | 399.0 | 399.1 |
| [super](super.json) | AMD EPYC 7763 64-Core Processor | 1,129.8 | 1,130.0 | 1,133.6 | 1,133.9 |
