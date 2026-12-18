# CCDProc and the tiled L.A.Cosmic detector

[Method](METHOD.md) · [Charts and example](README.md) · [Parity](PROOF.md) ·
[Source](https://github.com/BowangLan/rastropy/commit/62dc80b14d3c296662af7d61f6dc8f34fb798880) ·
[Public jobs](https://github.com/BowangLan/rastropy/actions/runs/50266608249)

Times are median batch means in milliseconds per invocation. Both stock
processes use the original packages. Off and On use the same Rastropy
build with detector fusion disabled and enabled. Both enable Rust filters.
Stock/On gives the total speedup. Off/On isolates fusion. Each
ratio is a median of paired ratios with a 95% bootstrap interval.
A stock/repeat interval extending outside 0.95–1.05 withholds both
speedups. Each size has a separate runner. Compare within rows.

Each Palomar detector call includes all four iterations and masked repair.
Only the complete reduction guide counts toward the project target.

## Wall time

### Full CCDProc guide

| Input | Rounds | Stock | Repeat | Off | On | Stock/On | Off/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [31 statements](guide.json) | 32 | 107.508 | 107.729 | 18.409 | 19.230 | 5.574× [5.509, 5.638] | 0.948× [0.937, 0.967] | 0.997× [0.996, 1.001] |

### Cosmic-ray cleaning

| Input | Rounds | Stock | Repeat | Off | On | Stock/On | Off/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [512 × 544](medium.json) | 16 | 404.753 | 402.742 | 50.945 | 11.688 | 34.624× [34.436, 34.816] | 4.376× [4.318, 4.425] | 1.005× [1.004, 1.006] |
| [1,536 × 1,568](large.json) | 12 | 4,048.895 | 4,061.972 | 548.208 | 121.739 | 33.274× [32.697, 33.504] | 4.507× [4.482, 4.523] | 0.996× [0.995, 0.998] |
| [4,128 × 2,080](super.json) | 8 | 12,958.826 | 12,902.593 | 1,675.116 | 372.235 | 34.816× [34.298, 35.486] | 4.475× [4.443, 4.493] | 1.001× [0.996, 1.008] |

## Process time

### Full CCDProc guide

| Input | Rounds | Stock | Repeat | Off | On | Stock/On | Off/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [31 statements](guide.json) | 32 | 107.502 | 107.722 | 18.406 | 19.235 | 5.573× [5.507, 5.637] | 0.948× [0.937, 0.967] | 0.997× [0.996, 1.001] |

### Cosmic-ray cleaning

| Input | Rounds | Stock | Repeat | Off | On | Stock/On | Off/On | Stock/repeat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [512 × 544](medium.json) | 16 | 404.739 | 402.717 | 50.950 | 11.689 | 34.622× [34.427, 34.798] | 4.376× [4.316, 4.424] | 1.005× [1.004, 1.006] |
| [1,536 × 1,568](large.json) | 12 | 4,048.558 | 4,061.492 | 548.125 | 121.735 | 33.271× [32.693, 33.499] | 4.507× [4.482, 4.523] | 0.996× [0.995, 0.998] |
| [4,128 × 2,080](super.json) | 8 | 12,954.247 | 12,900.418 | 1,674.676 | 372.195 | 34.806× [34.283, 35.488] | 4.475× [4.444, 4.493] | 1.001× [0.996, 1.008] |

## Peak memory

Highest process RSS in MiB. This includes setup, priming, all operations
and result checks.

| Input | CPU | Stock | Repeat | Off | On |
|---|---|---:|---:|---:|---:|
| 31 statements | AMD EPYC 7763 64-Core Processor | 127.4 | 127.2 | 130.8 | 128.8 |
| 512 × 544 | AMD EPYC 9V74 80-Core Processor | 160.3 | 160.4 | 160.3 | 160.0 |
| 1,536 × 1,568 | AMD EPYC 7763 64-Core Processor | 305.1 | 305.4 | 309.5 | 190.7 |
| 4,128 × 2,080 | AMD EPYC 9V45 96-Core Processor | 691.5 | 691.7 | 695.7 | 377.5 |
