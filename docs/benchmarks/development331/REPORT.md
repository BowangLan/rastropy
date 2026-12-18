# Cosmic-ray removal with adaptive regions

[Method](METHOD.md) · [Charts and example](README.md) · [Parity](PROOF.md) ·
[Source](https://github.com/BowangLan/rastropy/commit/3ec7aa7ea5e7fb258dc8dc00f63c3dbe4b312d7e) ·
[Public jobs](https://github.com/BowangLan/rastropy/actions/runs/50289634472)

Times are median batch means in milliseconds per invocation. Both stock
processes use the original packages. Off and On use the same Rastropy
build with the fused detector disabled and enabled. All three Rastropy
processes enable CCD arithmetic in the guide.
Earlier runs the prior release with the option enabled. Stock/On gives
the total speedup. Off/On isolates the option on the new build.
Earlier/On compares the two revisions on the same host. Each
ratio is a median of paired ratios with a 95% bootstrap interval.
A stock/repeat interval extending outside 0.95–1.05 withholds all
speedups. Each size has a separate runner. Compare within rows.

The clock includes scope setup, detector iterations and pixel repair.
All three Palomar inputs begin in memory. The guide runs a single
detector iteration and each Palomar image runs four.
Only the complete reduction guide counts toward the project target.

## Wall time

### Full CCDProc guide

| Input | Rounds | Stock | Repeat | Off | On | Earlier | Stock/On | Off/On | Earlier/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [31 statements](guide.json) | 40 | 90.310 | 90.326 | 11.836 | 13.053 | 11.773 | 6.923× [6.883, 6.953] | 0.905× [0.903, 0.909] | 0.899× [0.895, 0.902] | 1.000× [0.999, 1.002] |

### Cosmic-ray cleaning

| Input | Rounds | Stock | Repeat | Off | On | Earlier | Stock/On | Off/On | Earlier/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [512 × 544](medium.json) | 20 | 455.049 | 456.218 | 61.254 | 10.036 | 14.090 | 45.287× [44.621, 45.483] | 6.111× [6.069, 6.157] | 1.406× [1.393, 1.412] | 0.996× [0.995, 1.000] |
| [1,536 × 1,568](large.json) | 20 | 4,048.711 | 4,049.075 | 545.206 | 83.313 | 121.564 | 48.603× [48.380, 48.742] | 6.536× [6.520, 6.568] | 1.459× [1.452, 1.470] | 1.000× [0.999, 1.000] |
| [4,128 × 2,080](super.json) | 10 | 14,492.236 | 14,491.923 | 1,983.500 | 319.390 | 478.006 | 45.467× [44.611, 45.963] | 6.230× [6.071, 6.258] | 1.493× [1.472, 1.508] | 1.001× [0.999, 1.004] |

## Process time

### Full CCDProc guide

| Input | Rounds | Stock | Repeat | Off | On | Earlier | Stock/On | Off/On | Earlier/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [31 statements](guide.json) | 40 | 90.309 | 90.317 | 11.840 | 13.057 | 11.777 | 6.921× [6.881, 6.951] | 0.905× [0.903, 0.909] | 0.899× [0.896, 0.901] | 1.000× [0.999, 1.002] |

### Cosmic-ray cleaning

| Input | Rounds | Stock | Repeat | Off | On | Earlier | Stock/On | Off/On | Earlier/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [512 × 544](medium.json) | 20 | 455.014 | 456.203 | 61.259 | 10.042 | 14.096 | 45.257× [44.595, 45.461] | 6.108× [6.069, 6.153] | 1.406× [1.393, 1.413] | 0.996× [0.995, 1.000] |
| [1,536 × 1,568](large.json) | 20 | 4,048.297 | 4,048.240 | 545.166 | 83.313 | 121.563 | 48.604× [48.375, 48.744] | 6.536× [6.523, 6.567] | 1.459× [1.452, 1.470] | 1.000× [0.999, 1.000] |
| [4,128 × 2,080](super.json) | 10 | 14,488.486 | 14,489.356 | 1,983.009 | 319.365 | 477.944 | 45.455× [44.608, 45.948] | 6.230× [6.090, 6.258] | 1.493× [1.472, 1.508] | 1.001× [0.999, 1.004] |

## Peak memory

Highest process RSS in MiB. This includes setup, priming, all operations
and result checks.

| Input | CPU | Stock | Repeat | Off | On | Earlier |
|---|---|---:|---:|---:|---:|---:|
| 31 statements | AMD EPYC 9V74 80-Core Processor | 129.1 | 129.7 | 132.7 | 130.1 | 130.3 |
| 512 × 544 | AMD EPYC 7763 64-Core Processor | 160.5 | 160.4 | 160.7 | 160.4 | 160.6 |
| 1,536 × 1,568 | AMD EPYC 7763 64-Core Processor | 324.0 | 324.0 | 328.1 | 190.6 | 190.7 |
| 4,128 × 2,080 | AMD EPYC 7763 64-Core Processor | 708.1 | 708.1 | 712.3 | 377.2 | 377.4 |
