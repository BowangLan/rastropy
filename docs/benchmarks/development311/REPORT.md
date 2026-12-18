# Timing the M17 mosaics

[Source](https://github.com/BowangLan/rastropy/tree/71e2a3508d86d287c6aceca66f92c433c7afdc3c) ·
[Hosted jobs](https://github.com/BowangLan/rastropy/actions/runs/50197935152) ·
[Protocol](METHOD.md) · [Assumptions and checks](PROOF.md)

Each row compares four processes per round on the same logical CPU.
Times are median seconds over eight rounds. Ratios are medians of within-round
wall-time ratios with 95% bootstrap intervals. The previous build includes
WCS header preparation, projection, mapping reuse and Rust interpolation.
Both accelerated arms use one worker. Only the complete eight-tile guide counts
as a selected workflow. The last pass is already included in the total.

## Full elapsed time

| Input | Astropy | Repeat | Previous | Current | Astropy / current | Previous / current |
|---|---:|---:|---:|---:|---|---|
| [2 tiles](medium.json) | 1.1065 | 1.1064 | 0.5521 | 0.5452 | 2.031× [1.985, 2.085] | 1.020× [1.010, 1.026] |
| [4 tiles](large.json) | 2.4979 | 2.4983 | 1.2028 | 1.1861 | 2.109× [2.089, 2.123] | 1.011× [1.004, 1.018] |
| [8 tiles · guide](super.json) | 10.4302 | 10.4111 | 5.6347 | 5.5529 | 1.876× [1.870, 1.894] | 1.012× [1.008, 1.017] |

| Input | Astropy / repeat | Against stock | Against previous |
|---|---|---|---|
| 2 tiles | 0.996× [0.970, 1.018] | Faster | Inconclusive |
| 4 tiles | 1.000× [0.994, 1.007] | Faster | Inconclusive |
| 8 tiles · guide | 1.000× [0.996, 1.008] | Faster | Inconclusive |

## Last pass with background matching

| Input | Astropy | Repeat | Previous | Current | Astropy / current | Previous / current |
|---|---:|---:|---:|---:|---|---|
| [2 tiles](medium.json) | 0.5117 | 0.5105 | 0.0404 | 0.0295 | 17.304× [16.533, 18.301] | 1.352× [1.329, 1.419] |
| [4 tiles](large.json) | 1.1870 | 1.1877 | 0.0979 | 0.0779 | 15.330× [14.852, 15.614] | 1.277× [1.202, 1.299] |
| [8 tiles · guide](super.json) | 2.3326 | 2.3388 | 0.1991 | 0.1717 | 13.712× [13.478, 13.913] | 1.157× [1.139, 1.190] |

| Input | Astropy / repeat | Against stock | Against previous |
|---|---|---|---|
| 2 tiles | 0.998× [0.951, 1.008] | Faster | Faster |
| 4 tiles | 1.000× [0.992, 1.010] | Faster | Faster |
| 8 tiles · guide | 0.998× [0.993, 1.008] | Faster | Faster |

## CPU and memory

Each cell gives median process CPU seconds during the complete measurement
and the highest measured worker RSS in MiB. RSS includes interpreter setup
and observation of results. Each tier used a separate runner.

| Input | CPU model | Astropy | Repeat | Previous | Current |
|---|---|---:|---:|---:|---:|
| 2 tiles | AMD EPYC 9V45 96-Core Processor | 1.106 / 283.3 | 1.106 / 283.4 | 0.552 / 269.8 | 0.545 / 253.7 |
| 4 tiles | Intel(R) Xeon(R) 6975P-C | 2.497 / 339.5 | 2.498 / 339.6 | 1.203 / 337.7 | 1.186 / 341.7 |
| 8 tiles · guide | Intel(R) Xeon(R) 6975P-C | 10.430 / 630.6 | 10.408 / 630.6 | 5.633 / 765.7 | 5.550 / 765.7 |
