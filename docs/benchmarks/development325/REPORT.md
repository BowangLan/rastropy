# CCDProc and Palomar measurements

[Method](METHOD.md) · [Charts and example](README.md) · [Parity](PROOF.md) ·
[Source](https://github.com/BowangLan/rastropy/commit/7990da00c3be15cd492e49e4af073ffe4e71ab63) ·
[Public jobs](https://github.com/BowangLan/rastropy/actions/runs/50262279455)

Times are median batch means in milliseconds per invocation. Both stock
processes use the original packages. Off and On use the same Rastropy
build with the new separable median filters disabled and enabled.
Stock/On gives the total speedup. Off/On isolates the filters. Each
ratio is a median of paired ratios with a 95% bootstrap interval.
A stock/repeat interval extending outside 0.95–1.05 withholds both
speedups. Each size has a separate runner. Compare within rows.

Each Palomar detector call includes all four iterations and 17 filters.
The final table for each clock measures one filter in isolation.
Only the complete reduction guide counts toward the project target.

## Wall time

### Full CCDProc guide

| Input | Rounds | Stock | Repeat | Off | On | Stock/On | Off/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [31 statements](guide.json) | 32 | 90.466 | 90.420 | 22.304 | 13.230 | 6.830× [6.782, 6.875] | 1.682× [1.667, 1.693] | 1.000× [0.998, 1.001] |

### Cosmic-ray cleaning

| Input | Rounds | Stock | Repeat | Off | On | Stock/On | Off/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [512 × 544](medium.json) | 16 | 401.792 | 400.822 | 403.115 | 50.388 | 7.961× [7.939, 8.011] | 8.001× [7.971, 8.025] | 1.002× [1.002, 1.004] |
| [1,536 × 1,568](large.json) | 12 | 3,039.492 | 3,036.299 | 3,023.000 | 382.435 | 7.966× [7.918, 8.025] | 7.931× [7.820, 8.032] | 1.000× [0.993, 1.006] |
| [4,128 × 2,080](super.json) | 8 | 14,509.276 | 14,531.335 | 14,485.658 | 2,579.757 | 5.630× [5.596, 5.656] | 5.618× [5.609, 5.631] | 0.999× [0.996, 1.000] |

### Internal 7-pixel median

| Input | Rounds | Stock | Repeat | Off | On | Stock/On | Off/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [512 × 544](medium.json) | 16 | 20.620 | 20.791 | 21.603 | 1.317 | 15.666× [15.578, 15.759] | 16.438× [16.351, 16.543] | 0.992× [0.991, 0.994] |
| [1,536 × 1,568](large.json) | 12 | 154.215 | 153.653 | 153.655 | 3.250 | 47.259× [46.808, 47.463] | 47.433× [46.550, 47.840] | 1.001× [0.996, 1.008] |
| [4,128 × 2,080](super.json) | 8 | 704.112 | 703.548 | 703.707 | 18.592 | 37.766× [37.623, 38.057] | 37.819× [37.712, 37.896] | 0.999× [0.997, 1.005] |

## Process time

### Full CCDProc guide

| Input | Rounds | Stock | Repeat | Off | On | Stock/On | Off/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [31 statements](guide.json) | 32 | 90.469 | 90.419 | 22.302 | 13.235 | 6.827× [6.782, 6.875] | 1.682× [1.666, 1.693] | 1.000× [0.998, 1.001] |

### Cosmic-ray cleaning

| Input | Rounds | Stock | Repeat | Off | On | Stock/On | Off/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [512 × 544](medium.json) | 16 | 401.775 | 400.804 | 403.086 | 50.394 | 7.960× [7.938, 8.010] | 8.001× [7.971, 8.021] | 1.002× [1.002, 1.004] |
| [1,536 × 1,568](large.json) | 12 | 3,039.171 | 3,035.921 | 3,022.417 | 382.231 | 7.966× [7.918, 8.027] | 7.930× [7.820, 8.030] | 1.000× [0.992, 1.006] |
| [4,128 × 2,080](super.json) | 8 | 14,502.910 | 14,530.061 | 14,481.595 | 2,579.538 | 5.629× [5.596, 5.654] | 5.618× [5.609, 5.629] | 0.998× [0.996, 0.999] |

### Internal 7-pixel median

| Input | Rounds | Stock | Repeat | Off | On | Stock/On | Off/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [512 × 544](medium.json) | 16 | 20.620 | 20.792 | 21.605 | 1.320 | 15.637× [15.545, 15.722] | 16.403× [16.317, 16.508] | 0.992× [0.991, 0.994] |
| [1,536 × 1,568](large.json) | 12 | 154.207 | 153.646 | 153.653 | 3.255 | 47.181× [46.733, 47.395] | 47.358× [46.475, 47.767] | 1.001× [0.996, 1.008] |
| [4,128 × 2,080](super.json) | 8 | 703.982 | 703.338 | 703.604 | 18.578 | 37.789× [37.589, 38.036] | 37.806× [37.691, 37.963] | 0.999× [0.994, 1.004] |

## Peak memory

Highest process RSS in MiB. This includes setup, priming, all operations
and result checks. The detector and internal filter share each process.

| Input | CPU | Stock | Repeat | Off | On |
|---|---|---:|---:|---:|---:|
| 31 statements | AMD EPYC 9V74 80-Core Processor | 128.8 | 128.5 | 132.2 | 132.2 |
| 512 × 544 | AMD EPYC 9V74 80-Core Processor | 160.5 | 160.9 | 160.3 | 159.9 |
| 1,536 × 1,568 | AMD EPYC 9V45 96-Core Processor | 314.9 | 314.8 | 318.8 | 319.3 |
| 4,128 × 2,080 | INTEL(R) XEON(R) PLATINUM 8573C | 724.8 | 725.0 | 728.6 | 729.1 |
