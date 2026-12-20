# Jackknife estimates on SDSS DR12Q

[Astropy vs. Rust](README.md) · [Design](METHOD.md) · [Numerical contract](PROOF.md)
· [Prior build](https://github.com/BowangLan/rastropy/commit/3101479c3d841a9a0bc617160906099b3e6989fa) · [New build](https://github.com/BowangLan/rastropy/commit/289e53bac3d12ed133cf54dad91286ad00f98660) · [Run](https://github.com/BowangLan/rastropy/actions/runs/50566420647)

Each table gives median wall times in milliseconds and paired ratios
with 95% bootstrap intervals. Each row uses two stock processes and
two Rust wheels on one logical CPU. Both wheels enter and exit the
same scope and call the same Astropy public method. The previous
wheel processes one variance row at a time. The new one can process
several at once. The mean and median kernels are unchanged.

Inputs are observed redshift differences. A complete job reads the
catalog, applies cuts, computes all three estimates per bin and writes
ECSV. Prepared calls use only the subset indicated. Imports and Python
startup are outside the clock. Each size has a separate runner.

## FITS through ECSV

| Sample | Rows | Astropy | Prior | New | Astropy / new | Prior / new | Stock / repeat |
|---|---:|---:|---:|---:|---:|---:|---:|
| [medium](medium.json) | 7,441 | 996.81332 | 50.71870 | 39.04445 | 25.503× [25.041, 25.734] | 1.299× [1.281, 1.312] | 1.004× [1.003, 1.007] |
| [large](large.json) | 55,027 | 6,764.82151 | 145.72688 | 65.10370 | 104.499× [103.063, 104.719] | 2.242× [2.216, 2.255] | 0.999× [0.997, 1.002] |
| [super](super.json) | 283,225 | 17,967.15762 | 488.10209 | 307.28882 | 58.553× [58.140, 58.701] | 1.585× [1.569, 1.598] | 0.996× [0.990, 1.003] |

## Mean

| Sample | Rows | Astropy | Prior | New | Astropy / new | Prior / new | Stock / repeat |
|---|---:|---:|---:|---:|---:|---:|---:|
| [medium](medium.json) | 1,573 | 10.73382 | 0.05085 | 0.05182 | 206.930× [205.905, 209.035] | 0.983× [0.981, 0.985] | 1.006× [1.000, 1.015] |
| [large](large.json) | 3,067 | 31.81720 | 0.07206 | 0.07248 | 438.718× [435.441, 442.501] | 0.994× [0.990, 1.001] | 0.996× [0.987, 1.000] |
| [super](super.json) | 7,441 | 122.47258 | 0.23276 | 0.23070 | 529.555× [526.930, 541.262] | 1.008× [0.998, 1.019] | 1.002× [0.984, 1.008] |

## Median

| Sample | Rows | Astropy | Prior | New | Astropy / new | Prior / new | Stock / repeat |
|---|---:|---:|---:|---:|---:|---:|---:|
| [medium](medium.json) | 1,573 | 26.34415 | 0.04981 | 0.05108 | 517.003× [514.232, 518.618] | 0.976× [0.974, 0.989] | 0.999× [0.992, 1.002] |
| [large](large.json) | 3,067 | 125.74410 | 0.07827 | 0.07850 | 1604.867× [1595.463, 1613.318] | 0.997× [0.985, 1.002] | 1.001× [0.998, 1.008] |
| [super](super.json) | 7,441 | 379.01397 | 0.12251 | 0.11942 | 3172.066× [3106.687, 3183.751] | 1.014× [0.995, 1.048] | 1.013× [1.002, 1.018] |

## Standard deviation

| Sample | Rows | Astropy | Prior | New | Astropy / new | Prior / new | Stock / repeat |
|---|---:|---:|---:|---:|---:|---:|---:|
| [medium](medium.json) | 1,573 | 18.52480 | 0.60681 | 0.28053 | 66.174× [65.469, 66.875] | 2.158× [2.133, 2.180] | 0.993× [0.983, 0.998] |
| [large](large.json) | 3,067 | 49.69631 | 2.11433 | 0.78688 | 63.475× [62.355, 64.273] | 2.692× [2.669, 2.735] | 1.000× [0.982, 1.013] |
| [super](super.json) | 7,441 | 206.97977 | 17.76636 | 7.90214 | 26.375× [26.154, 26.462] | 2.252× [2.237, 2.302] | 1.009× [1.001, 1.018] |

## Whole-process peak memory in MiB

These are cumulative process peaks, including setup and checks. Each
process runs the file job and the three prepared cases. Absolute memory
figures depend on the installed environment.

| Sample | CPU | Lanes available | Astropy | Repeat | Prior | New |
|---|---|---:|---:|---:|---:|---:|
| medium | Intel(R) Xeon(R) 6975P-C | 8 | 542.2 | 542.3 | 219.7 | 220.0 |
| large | Intel(R) Xeon(R) 6975P-C | 8 | 524.7 | 524.2 | 220.9 | 220.8 |
| super | AMD EPYC 9V74 80-Core Processor | 8 | 567.8 | 568.5 | 228.5 | 227.8 |

Each comparison retains 12 paired rounds and one unscored warmup.
Stock / repeat must have its full interval within 0.95 to 1.05.
A gain requires a ratio above 1.05 and an interval above one. A loss
requires a ratio below 0.95 and an interval below one. Intervals use
10,000 whole-round bootstrap samples. Dividing table medians may give
a different ratio. Near-equal times for unchanged code can vary
between builds.

All timed results matched their own stock warmup. All exported files,
column values and prepared estimates also matched the earlier
[local reference](../development309/local.json). Each new wheel checked
every leave-one-out variance independently against NumPy before timing.
The [four-lane checks](independent.json) give the same row fingerprints.
These studies contribute no votes to the ten-project comparison.
