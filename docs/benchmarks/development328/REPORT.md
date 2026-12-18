# Tiled CCDData arithmetic and the CCDProc guide

[Method](METHOD.md) · [Charts and example](README.md) · [Parity](PROOF.md) ·
[Source](https://github.com/BowangLan/rastropy/commit/bbb68f654aeaf6adb17270e3940bd7dec00834d2) ·
[Public jobs](https://github.com/BowangLan/rastropy/actions/runs/50274855023)

Times are median batch means in milliseconds per invocation. Both stock
processes use the original packages. Off and On use the same Rastropy
build with CCD arithmetic disabled and enabled. Both use independent error propagation.
Earlier runs the prior release with the option enabled. Stock/On gives
the total speedup. Off/On isolates the option on the new build.
Earlier/On compares the two revisions on the same host. Each
ratio is a median of paired ratios with a 95% bootstrap interval.
A stock/repeat interval extending outside 0.95–1.05 withholds all
speedups. Each size has a separate runner. Compare within rows.

Each Palomar timing includes context setup and uses a prepared frame.
Only the complete reduction guide counts toward the project target.

## Wall time

### Full CCDProc guide

| Input | Rounds | Stock | Repeat | Off | On | Earlier | Stock/On | Off/On | Earlier/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [31 statements](guide.json) | 40 | 81.307 | 81.044 | 13.613 | 12.388 | 13.107 | 6.565× [6.513, 6.599] | 1.102× [1.095, 1.105] | 1.058× [1.051, 1.061] | 1.003× [1.003, 1.004] |

### Subtract background and apply gain

| Input | Rounds | Stock | Repeat | Off | On | Earlier | Stock/On | Off/On | Earlier/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [512 × 544](medium.json) | 20 | 2.350 | 2.365 | 2.434 | 1.255 | 2.707 | 1.836× [1.810, 1.900] | 1.907× [1.848, 1.925] | 2.145× [2.106, 2.174] | 0.994× [0.984, 1.019] |
| [1,536 × 1,568](large.json) | 20 | 18.928 | 18.596 | 14.820 | 9.587 | 16.054 | 1.966× [1.953, 1.988] | 1.550× [1.540, 1.557] | 1.676× [1.668, 1.691] | 1.016× [1.010, 1.028] |
| [4,128 × 2,080](super.json) | 10 | 74.327 | 74.325 | 51.307 | 29.918 | 55.821 | 2.468× [2.410, 2.505] | 1.717× [1.632, 1.731] | 1.844× [1.797, 1.887] | 1.005× [0.989, 1.018] |

### Apply gain

| Input | Rounds | Stock | Repeat | Off | On | Earlier | Stock/On | Off/On | Earlier/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [512 × 544](medium.json) | 20 | 1.824 | 1.722 | 1.866 | 0.992 | 1.751 | Noisy repeat | Noisy repeat | Noisy repeat | 1.064× [1.030, 1.116] |
| [1,536 × 1,568](large.json) | 20 | 11.501 | 11.413 | 8.848 | 4.375 | 7.221 | 2.624× [2.594, 2.646] | 2.021× [2.014, 2.046] | 1.654× [1.649, 1.660] | 1.007× [1.001, 1.010] |
| [4,128 × 2,080](super.json) | 10 | 42.586 | 42.537 | 31.477 | 15.461 | 25.644 | 2.753× [2.693, 2.799] | 2.009× [1.961, 2.082] | 1.657× [1.628, 1.673] | 1.008× [0.989, 1.018] |

### Subtract background

| Input | Rounds | Stock | Repeat | Off | On | Earlier | Stock/On | Off/On | Earlier/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [512 × 544](medium.json) | 20 | 1.066 | 1.087 | 1.095 | 0.799 | 1.657 | 1.329× [1.277, 1.380] | 1.367× [1.335, 1.392] | 2.083× [2.023, 2.132] | 0.993× [0.967, 1.007] |
| [1,536 × 1,568](large.json) | 20 | 8.458 | 8.387 | 5.368 | 4.321 | 8.089 | 1.961× [1.943, 1.973] | 1.241× [1.238, 1.247] | 1.882× [1.863, 1.891] | 1.009× [1.001, 1.016] |
| [4,128 × 2,080](super.json) | 10 | 29.774 | 30.160 | 19.174 | 15.378 | 30.368 | 1.931× [1.900, 1.958] | 1.258× [1.221, 1.266] | 1.953× [1.904, 2.040] | 0.984× [0.971, 1.006] |

### Copy image

| Input | Rounds | Stock | Repeat | Off | On | Earlier | Stock/On | Off/On | Earlier/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [512 × 544](medium.json) | 20 | 0.629 | 0.658 | 0.761 | 0.677 | 0.823 | Noisy repeat | Noisy repeat | Noisy repeat | 0.978× [0.921, 1.022] |
| [1,536 × 1,568](large.json) | 20 | 4.534 | 5.106 | 5.251 | 3.196 | 2.733 | Noisy repeat | Noisy repeat | Noisy repeat | 0.890× [0.885, 0.895] |
| [4,128 × 2,080](super.json) | 10 | 18.821 | 18.840 | 18.924 | 12.543 | 12.612 | 1.501× [1.477, 1.517] | 1.508× [1.490, 1.530] | 1.000× [0.993, 1.025] | 1.000× [0.988, 1.004] |

## Process time

### Full CCDProc guide

| Input | Rounds | Stock | Repeat | Off | On | Earlier | Stock/On | Off/On | Earlier/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [31 statements](guide.json) | 40 | 81.306 | 81.045 | 13.618 | 12.394 | 13.114 | 6.562× [6.511, 6.596] | 1.102× [1.095, 1.105] | 1.058× [1.051, 1.061] | 1.003× [1.003, 1.004] |

### Subtract background and apply gain

| Input | Rounds | Stock | Repeat | Off | On | Earlier | Stock/On | Off/On | Earlier/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [512 × 544](medium.json) | 20 | 2.355 | 2.370 | 2.439 | 1.260 | 2.712 | 1.834× [1.808, 1.897] | 1.903× [1.845, 1.921] | 2.140× [2.102, 2.172] | 0.994× [0.984, 1.019] |
| [1,536 × 1,568](large.json) | 20 | 18.926 | 18.603 | 14.825 | 9.594 | 16.060 | 1.966× [1.953, 1.988] | 1.550× [1.540, 1.557] | 1.676× [1.668, 1.690] | 1.016× [1.010, 1.027] |
| [4,128 × 2,080](super.json) | 10 | 74.333 | 74.324 | 51.312 | 29.924 | 55.813 | 2.468× [2.409, 2.503] | 1.716× [1.631, 1.731] | 1.844× [1.797, 1.887] | 1.005× [0.989, 1.018] |

### Apply gain

| Input | Rounds | Stock | Repeat | Off | On | Earlier | Stock/On | Off/On | Earlier/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [512 × 544](medium.json) | 20 | 1.828 | 1.727 | 1.870 | 0.996 | 1.755 | Noisy repeat | Noisy repeat | Noisy repeat | 1.064× [1.030, 1.115] |
| [1,536 × 1,568](large.json) | 20 | 11.507 | 11.419 | 8.850 | 4.381 | 7.222 | 2.621× [2.591, 2.643] | 2.019× [2.012, 2.044] | 1.653× [1.646, 1.659] | 1.007× [1.000, 1.010] |
| [4,128 × 2,080](super.json) | 10 | 42.589 | 42.543 | 31.484 | 15.459 | 25.650 | 2.768× [2.700, 2.798] | 2.009× [1.960, 2.082] | 1.663× [1.640, 1.674] | 1.008× [0.989, 1.018] |

### Subtract background

| Input | Rounds | Stock | Repeat | Off | On | Earlier | Stock/On | Off/On | Earlier/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [512 × 544](medium.json) | 20 | 1.071 | 1.093 | 1.099 | 0.804 | 1.662 | 1.327× [1.275, 1.378] | 1.365× [1.333, 1.389] | 2.078× [2.018, 2.125] | 0.994× [0.967, 1.007] |
| [1,536 × 1,568](large.json) | 20 | 8.464 | 8.390 | 5.374 | 4.327 | 8.092 | 1.960× [1.940, 1.969] | 1.241× [1.238, 1.246] | 1.880× [1.862, 1.891] | 1.008× [1.001, 1.015] |
| [4,128 × 2,080](super.json) | 10 | 29.774 | 30.166 | 19.181 | 15.335 | 30.375 | 1.938× [1.900, 1.960] | 1.259× [1.220, 1.266] | 1.954× [1.911, 2.039] | 0.984× [0.971, 1.006] |

### Copy image

| Input | Rounds | Stock | Repeat | Off | On | Earlier | Stock/On | Off/On | Earlier/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [512 × 544](medium.json) | 20 | 0.633 | 0.662 | 0.765 | 0.681 | 0.828 | Noisy repeat | Noisy repeat | Noisy repeat | 0.978× [0.919, 1.022] |
| [1,536 × 1,568](large.json) | 20 | 4.539 | 5.112 | 5.256 | 3.201 | 2.739 | Noisy repeat | Noisy repeat | Noisy repeat | 0.890× [0.884, 0.895] |
| [4,128 × 2,080](super.json) | 10 | 18.826 | 18.838 | 18.929 | 12.549 | 12.618 | 1.501× [1.479, 1.517] | 1.508× [1.492, 1.530] | 1.000× [0.995, 1.026] | 1.002× [0.988, 1.004] |

## Peak memory

Highest process RSS in MiB. This includes setup, priming, all operations
and result checks.

| Input | CPU | Stock | Repeat | Off | On | Earlier |
|---|---|---:|---:|---:|---:|---:|
| 31 statements | Intel(R) Xeon(R) 6975P-C | 128.8 | 129.3 | 132.7 | 133.0 | 133.5 |
| 512 × 544 | AMD EPYC 9V74 80-Core Processor | 159.9 | 160.2 | 160.1 | 160.0 | 160.1 |
| 1,536 × 1,568 | AMD EPYC 9V45 96-Core Processor | 315.2 | 315.3 | 299.3 | 299.2 | 299.5 |
| 4,128 × 2,080 | AMD EPYC 9V45 96-Core Processor | 863.5 | 863.6 | 734.8 | 735.0 | 734.9 |
