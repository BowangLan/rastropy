# Jackknife estimates on SDSS DR12Q

[Measured source](https://github.com/BowangLan/rastropy/commit/95f48385673f1e18fbfb50c2d7c01c40b09bdbb0) ·
[Protocol](METHOD.md) ·
[Main comparison](results.html) · [Parity limits](PROOF.md)

Times are medians in milliseconds per call. Ratios summarize paired
rounds and show 95% bootstrap intervals. Each size uses a separate
runner. Stream uses `np.delete` for each observation. The current
build includes entering and leaving the acceleration scope.
The first comparison includes opening the full FITS file and writing
a new ECSV table. Each remaining comparison uses a prepared sample.

## FITS through ECSV

| Sample | Rounds | Stock | Control | Stream | Current | Stock/current | Stream/current | Stock/control | vs stock | vs stream |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| medium | 16 | 595.211 | 595.629 | 468.716 | 62.086 | 9.590× [9.332, 9.703] | 7.542× [7.411, 7.656] | 0.999× [0.996, 1.002] | Faster | Faster |
| large | 12 | 4,029.028 | 4,039.961 | 3,095.919 | 152.297 | 26.533× [26.328, 26.658] | 20.279× [20.188, 20.471] | 0.995× [0.992, 1.002] | Faster | Faster |
| super | 8 | 20,289.014 | 20,463.159 | 17,398.530 | 474.761 | 42.747× [41.837, 43.321] | 36.635× [35.818, 37.207] | 0.992× [0.985, 0.994] | Faster | Faster |

## Mean

| Sample | Rounds | Stock | Control | Stream | Current | Stock/current | Stream/current | Stock/control | vs stock | vs stream |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| medium | 16 | 11.201 | 11.076 | 8.121 | 0.059 | 190.734× [188.741, 192.478] | 137.534× [136.226, 138.531] | 1.009× [1.006, 1.021] | Faster | Faster |
| large | 12 | 26.900 | 27.174 | 17.288 | 0.087 | 309.301× [308.088, 312.172] | 198.503× [197.434, 200.103] | 0.989× [0.985, 1.003] | Faster | Faster |
| super | 8 | 123.846 | 125.118 | 71.519 | 0.238 | 519.199× [513.383, 538.657] | 301.354× [295.106, 304.697] | 0.985× [0.969, 1.029] | Faster | Faster |

## Median

| Sample | Rounds | Stock | Control | Stream | Current | Stock/current | Stream/current | Stock/control | vs stock | vs stream |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| medium | 16 | 27.058 | 26.750 | 23.783 | 0.047 | 579.341× [568.185, 582.959] | 508.264× [497.960, 511.939] | 1.011× [1.005, 1.015] | Faster | Faster |
| large | 12 | 82.002 | 83.107 | 72.005 | 0.061 | 1337.006× [1324.967, 1343.334] | 1177.206× [1161.439, 1184.143] | 0.988× [0.983, 0.994] | Faster | Faster |
| super | 8 | 510.966 | 502.450 | 459.908 | 0.141 | 3637.208× [3593.587, 3689.022] | 3273.472× [3241.660, 3312.880] | 1.014× [1.004, 1.023] | Faster | Faster |

## Standard deviation

| Sample | Rounds | Stock | Control | Stream | Current | Stock/current | Stream/current | Stock/control | vs stock | vs stream |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| medium | 16 | 20.801 | 20.632 | 17.794 | 0.721 | 28.584× [28.092, 29.123] | 24.660× [24.028, 24.735] | 1.008× [1.002, 1.012] | Faster | Faster |
| large | 12 | 47.870 | 48.609 | 38.861 | 2.638 | 18.287× [18.028, 18.349] | 14.807× [14.531, 14.963] | 0.985× [0.979, 0.998] | Faster | Faster |
| super | 8 | 220.449 | 225.925 | 177.144 | 17.275 | 12.783× [12.619, 13.031] | 10.213× [10.113, 10.377] | 0.985× [0.970, 0.988] | Faster | Faster |

## Peak memory

Maximum recorded worker RSS in MiB includes warmup, setup, previous
visits and checks. Values measure complete processes.

| Raw data | CPU | Stock | Control | Stream | Current |
|---|---|---:|---:|---:|---:|
| [medium](medium.json) | AMD EPYC 9V74 80-Core Processor | 541.6 | 540.8 | 215.9 | 218.8 |
| [large](large.json) | AMD EPYC 9V74 80-Core Processor | 524.5 | 523.8 | 217.0 | 218.8 |
| [super](super.json) | AMD EPYC 7763 64-Core Processor | 565.9 | 565.1 | 219.9 | 222.9 |
