# ZTF catalogue matching and astrometric offsets

Measurements at [4158895](https://github.com/BowangLan/rastropy/commit/4158895e2af4661f8f6993e2ea8e0de62c25ded5) · Previous build from `5a9c1a7`

[Method](METHOD.md) · [Interactive results](results.html) · [Parity limits](PROOF.md)

Times are medians of per-batch means in milliseconds per call. Each
ratio is the median of paired ratios over complete rounds with a 95%
percentile bootstrap interval. Both stock processes run without Rastropy.
Both Rastropy builds enable the geometry scope. Comparisons are
within a row. These cases have no additional project weight.

## Match and measure

| Case | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| Medium · match and measure | 16 | 55.011 | 54.237 | 54.695 | 50.547 | 1.093× [1.088, 1.097] | 1.087× [1.083, 1.089] | 1.014× [1.010, 1.022] | Faster | Faster |
| Large · match and measure | 12 | 513.626 | 515.587 | 515.778 | 502.861 | 1.021× [1.020, 1.023] | 1.026× [1.024, 1.027] | 0.996× [0.995, 0.997] | Inconclusive | Inconclusive |
| Super · match and measure | 8 | 2,003.957 | 1,988.906 | 1,994.459 | 1,899.745 | 1.047× [1.033, 1.068] | 1.049× [1.032, 1.055] | 1.008× [0.988, 1.013] | Inconclusive | Inconclusive |

## Prepared matched pairs

| Case | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| Medium · matched offsets | 16 | 6.462 | 6.527 | 6.575 | 2.659 | 2.454× [2.439, 2.485] | 2.500× [2.454, 2.516] | 1.002× [0.994, 1.009] | Faster | Faster |
| Large · matched offsets | 12 | 52.884 | 52.531 | 48.933 | 25.031 | 2.111× [2.108, 2.116] | 1.955× [1.949, 1.956] | 1.006× [1.005, 1.007] | Faster | Faster |
| Super · matched offsets | 8 | 216.184 | 214.787 | 193.173 | 104.237 | 2.074× [2.005, 2.159] | 1.848× [1.799, 1.864] | 1.007× [0.925, 1.043] | Unstable control | Unstable control |

## Field offsets

| Case | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| Medium · field offsets | 16 | 9.716 | 9.703 | 7.588 | 5.947 | 1.630× [1.616, 1.640] | 1.278× [1.273, 1.293] | 0.998× [0.992, 1.005] | Faster | Faster |
| Large · field offsets | 12 | 78.453 | 76.977 | 69.100 | 53.559 | 1.464× [1.461, 1.473] | 1.290× [1.288, 1.293] | 1.020× [1.017, 1.025] | Faster | Faster |
| Super · field offsets | 8 | 308.384 | 306.699 | 257.853 | 204.993 | 1.505× [1.457, 1.543] | 1.251× [1.234, 1.274] | 1.004× [0.990, 1.039] | Faster | Faster |

## Peak memory

Cumulative worker high-water marks in MiB, including warmup, setup and
correctness checks. Later measurements may include earlier allocations.
Each size uses a separate public runner.

| Raw data | CPU | Stock | Control | Previous | Current |
|---|---|---:|---:|---:|---:|
| [medium](medium.json) | AMD EPYC 7763 64-Core Processor | 113.3 | 113.2 | 115.1 | 115.1 |
| [large](large.json) | AMD EPYC 9V74 80-Core Processor | 277.9 | 277.9 | 280.3 | 280.4 |
| [super](super.json) | AMD EPYC 9V45 96-Core Processor | 888.2 | 884.1 | 886.7 | 887.7 |
