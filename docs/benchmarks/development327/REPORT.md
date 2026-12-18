# CCDData arithmetic and the CCDProc guide

[Method](METHOD.md) · [Charts and example](README.md) · [Parity](PROOF.md) ·
[Source](https://github.com/BowangLan/rastropy/commit/f38541c9387647b06189a3dcbf1ffaaa068f7a88) ·
[Public jobs](https://github.com/BowangLan/rastropy/actions/runs/50271193618)

Times are median batch means in milliseconds per invocation. Both stock
processes use the original packages. Off and On use the same Rastropy
build with CCD arithmetic disabled and enabled. Both use independent error propagation.
Stock/On gives the total speedup. Off/On isolates the new option. Each
ratio is a median of paired ratios with a 95% bootstrap interval.
A stock/repeat interval extending outside 0.95–1.05 withholds both
speedups. Each size has a separate runner. Compare within rows.

Each Palomar timing includes context setup and uses a prepared frame.
Only the complete reduction guide counts toward the project target.

## Wall time

### Full CCDProc guide

| Input | Rounds | Stock | Repeat | Off | On | Stock/On | Off/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [31 statements](guide.json) | 32 | 90.138 | 89.995 | 13.013 | 12.287 | 7.339× [7.324, 7.346] | 1.059× [1.057, 1.061] | 1.001× [1.001, 1.001] |

### Subtract background and apply gain

| Input | Rounds | Stock | Repeat | Off | On | Stock/On | Off/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [512 × 544](medium.json) | 16 | 2.595 | 2.601 | 2.711 | 3.163 | 0.822× [0.810, 0.827] | 0.856× [0.853, 0.858] | 0.992× [0.983, 0.998] |
| [1,536 × 1,568](large.json) | 12 | 20.378 | 20.343 | 16.003 | 17.590 | 1.159× [1.138, 1.181] | 0.911× [0.901, 0.924] | 1.013× [0.983, 1.026] |
| [4,128 × 2,080](super.json) | 8 | 79.112 | 79.110 | 61.358 | 66.190 | 1.196× [1.193, 1.203] | 0.928× [0.927, 0.934] | 1.001× [0.992, 1.006] |

### Apply gain

| Input | Rounds | Stock | Repeat | Off | On | Stock/On | Off/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [512 × 544](medium.json) | 16 | 1.896 | 1.918 | 2.054 | 1.933 | 0.980× [0.961, 0.993] | 1.065× [1.059, 1.072] | 0.982× [0.968, 1.009] |
| [1,536 × 1,568](large.json) | 12 | 12.389 | 12.420 | 9.510 | 8.207 | 1.502× [1.492, 1.536] | 1.164× [1.139, 1.184] | 0.993× [0.964, 1.019] |
| [4,128 × 2,080](super.json) | 8 | 45.648 | 45.578 | 38.727 | 30.428 | 1.500× [1.490, 1.512] | 1.272× [1.270, 1.278] | 1.001× [0.980, 1.009] |

### Subtract background

| Input | Rounds | Stock | Repeat | Off | On | Stock/On | Off/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [512 × 544](medium.json) | 16 | 1.128 | 1.131 | 1.202 | 1.906 | 0.590× [0.577, 0.596] | 0.631× [0.622, 0.639] | 0.992× [0.981, 1.005] |
| [1,536 × 1,568](large.json) | 12 | 9.082 | 9.028 | 5.955 | 9.043 | Noisy repeat | Noisy repeat | 0.995× [0.933, 1.015] |
| [4,128 × 2,080](super.json) | 8 | 31.919 | 31.966 | 22.338 | 35.491 | 0.900× [0.895, 0.910] | 0.628× [0.624, 0.638] | 0.999× [0.997, 1.008] |

### Copy image

| Input | Rounds | Stock | Repeat | Off | On | Stock/On | Off/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [512 × 544](medium.json) | 16 | 0.615 | 0.646 | 0.827 | 0.811 | Noisy repeat | Noisy repeat | 0.952× [0.926, 0.966] |
| [1,536 × 1,568](large.json) | 12 | 5.554 | 5.048 | 5.891 | 3.762 | Noisy repeat | Noisy repeat | 1.102× [1.067, 1.119] |
| [4,128 × 2,080](super.json) | 8 | 20.131 | 20.027 | 20.415 | 13.476 | 1.496× [1.486, 1.501] | 1.515× [1.499, 1.532] | 1.006× [1.002, 1.013] |

## Process time

### Full CCDProc guide

| Input | Rounds | Stock | Repeat | Off | On | Stock/On | Off/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [31 statements](guide.json) | 32 | 90.141 | 89.993 | 13.017 | 12.291 | 7.336× [7.321, 7.344] | 1.059× [1.057, 1.061] | 1.001× [1.000, 1.001] |

### Subtract background and apply gain

| Input | Rounds | Stock | Repeat | Off | On | Stock/On | Off/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [512 × 544](medium.json) | 16 | 2.599 | 2.606 | 2.715 | 3.167 | 0.823× [0.810, 0.827] | 0.856× [0.853, 0.859] | 0.993× [0.983, 0.998] |
| [1,536 × 1,568](large.json) | 12 | 20.382 | 20.348 | 16.011 | 17.596 | 1.159× [1.139, 1.181] | 0.911× [0.901, 0.923] | 1.013× [0.983, 1.026] |
| [4,128 × 2,080](super.json) | 8 | 79.119 | 79.119 | 61.355 | 66.192 | 1.196× [1.193, 1.202] | 0.928× [0.927, 0.934] | 1.001× [0.992, 1.006] |

### Apply gain

| Input | Rounds | Stock | Repeat | Off | On | Stock/On | Off/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [512 × 544](medium.json) | 16 | 1.899 | 1.923 | 2.058 | 1.936 | 0.980× [0.961, 0.993] | 1.065× [1.059, 1.072] | 0.982× [0.968, 1.009] |
| [1,536 × 1,568](large.json) | 12 | 12.396 | 12.390 | 9.516 | 8.214 | 1.502× [1.491, 1.535] | 1.164× [1.139, 1.183] | 0.998× [0.964, 1.019] |
| [4,128 × 2,080](super.json) | 8 | 45.649 | 45.573 | 38.730 | 30.435 | 1.500× [1.489, 1.512] | 1.272× [1.270, 1.278] | 1.001× [0.980, 1.009] |

### Subtract background

| Input | Rounds | Stock | Repeat | Off | On | Stock/On | Off/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [512 × 544](medium.json) | 16 | 1.132 | 1.134 | 1.206 | 1.910 | 0.591× [0.578, 0.597] | 0.632× [0.623, 0.639] | 0.992× [0.981, 1.005] |
| [1,536 × 1,568](large.json) | 12 | 9.089 | 9.035 | 5.954 | 9.050 | 1.001× [0.979, 1.020] | 0.653× [0.644, 0.663] | 0.995× [0.966, 1.018] |
| [4,128 × 2,080](super.json) | 8 | 31.917 | 31.973 | 22.345 | 35.498 | 0.900× [0.895, 0.910] | 0.628× [0.624, 0.638] | 0.999× [0.996, 1.008] |

### Copy image

| Input | Rounds | Stock | Repeat | Off | On | Stock/On | Off/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [512 × 544](medium.json) | 16 | 0.618 | 0.649 | 0.831 | 0.815 | Noisy repeat | Noisy repeat | 0.952× [0.926, 0.965] |
| [1,536 × 1,568](large.json) | 12 | 5.561 | 5.033 | 5.897 | 3.768 | Noisy repeat | Noisy repeat | 1.102× [1.071, 1.119] |
| [4,128 × 2,080](super.json) | 8 | 20.137 | 20.034 | 20.421 | 13.482 | 1.495× [1.486, 1.500] | 1.515× [1.499, 1.532] | 1.006× [1.002, 1.013] |

## Peak memory

Highest process RSS in MiB. This includes setup, priming, all operations
and result checks.

| Input | CPU | Stock | Repeat | Off | On |
|---|---|---:|---:|---:|---:|
| 31 statements | AMD EPYC 9V74 80-Core Processor | 128.8 | 129.0 | 132.5 | 133.3 |
| 512 × 544 | AMD EPYC 7763 64-Core Processor | 160.3 | 160.4 | 160.3 | 160.3 |
| 1,536 × 1,568 | AMD EPYC 9V45 96-Core Processor | 315.4 | 315.4 | 300.0 | 299.7 |
| 4,128 × 2,080 | AMD EPYC 9V74 80-Core Processor | 863.9 | 863.7 | 735.4 | 735.4 |
