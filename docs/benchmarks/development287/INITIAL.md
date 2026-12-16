# CCD spatial filtering and reduction

Initial measurements at fdaba74 · [Reason for repeating](REPLAY.md)

[Method](METHOD.md) · [Interactive results](results.html) · [Parity limits](PROOF.md)

Times are medians of per-batch means in milliseconds per call. Each
ratio is the median of paired ratios over complete rounds with a 95%
percentile bootstrap interval. Both stock processes run without Rastropy.
Both Rastropy builds enable the same two scopes. Comparisons are
within a row. The full CCDProc guide is the sole project measurement.

## Complete reductions

| Case | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| CCDProc guide | 32 | 76.576 | 76.818 | 21.018 | 20.732 | 3.683× [3.656, 3.724] | 1.006× [0.995, 1.020] | 0.999× [0.996, 1.004] | Faster | Inconclusive |
| Medium · full reduction | 16 | 939.865 | 939.694 | 27.201 | 21.266 | 44.093× [43.882, 44.293] | 1.277× [1.272, 1.284] | 0.999× [0.998, 1.002] | Faster | Faster |
| Large · full reduction | 12 | 6,999.487 | 6,999.587 | 181.059 | 130.455 | 53.757× [53.451, 54.145] | 1.384× [1.377, 1.393] | 1.000× [0.999, 1.003] | Faster | Faster |
| Super · full reduction | 8 | 25,000.726 | 25,004.916 | 674.338 | 507.530 | 49.248× [48.926, 49.570] | 1.328× [1.320, 1.336] | 1.000× [0.999, 1.000] | Faster | Faster |

## 11 × 11 median only

| Case | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| Medium · 11 × 11 median | 16 | 463.189 | 462.639 | 13.156 | 7.113 | 64.840× [64.488, 65.141] | 1.850× [1.840, 1.862] | 1.000× [0.993, 1.001] | Faster | Faster |
| Large · 11 × 11 median | 12 | 3,453.869 | 3,454.126 | 93.124 | 43.624 | 79.159× [78.335, 80.118] | 2.137× [2.118, 2.151] | 1.000× [1.000, 1.001] | Faster | Faster |
| Super · 11 × 11 median | 8 | 12,313.667 | 12,312.425 | 326.748 | 160.118 | 76.976× [75.638, 77.770] | 2.041× [2.006, 2.063] | 1.000× [1.000, 1.001] | Faster | Faster |

## 15 × 15 median only

| Case | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| Medium · 15 × 15 median | 16 | 816.316 | 816.990 | 16.775 | 7.721 | 105.546× [105.060, 106.311] | 2.175× [2.165, 2.190] | 0.999× [0.993, 1.000] | Faster | Faster |
| Large · 15 × 15 median | 12 | 6,109.712 | 6,109.377 | 119.911 | 47.557 | 128.585× [125.829, 129.159] | 2.519× [2.456, 2.539] | 1.001× [1.000, 1.003] | Faster | Faster |
| Super · 15 × 15 median | 8 | 21,770.048 | 21,795.198 | 421.350 | 172.831 | 125.943× [122.299, 127.984] | 2.438× [2.365, 2.478] | 0.999× [0.998, 1.000] | Faster | Faster |

## Peak memory

Cumulative worker high-water marks in MiB, including warmup, setup and
correctness checks. Later measurements may include earlier allocations.
Each size uses a separate public runner.

| Raw data | CPU | Stock | Control | Previous | Current |
|---|---|---:|---:|---:|---:|
| [guide](initial-guide.json) | AMD EPYC 9V45 96-Core Processor | 128.2 | 127.9 | 131.5 | 131.2 |
| [medium](initial-medium.json) | AMD EPYC 7763 64-Core Processor | 158.6 | 158.7 | 158.5 | 158.6 |
| [large](initial-large.json) | AMD EPYC 9V74 80-Core Processor | 404.6 | 404.7 | 399.2 | 399.1 |
| [super](initial-super.json) | AMD EPYC 9V74 80-Core Processor | 1,128.4 | 1,128.4 | 1,132.1 | 1,132.1 |
