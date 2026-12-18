# ZTF variability measurements

[Measured revision](https://github.com/BowangLan/rastropy/tree/3afb9ac8d63cbcdaa6ad85be42546717850dd7b7) ·
[Three hosted jobs](https://github.com/BowangLan/rastropy/actions/runs/50244323328) ·
[Timing plan](METHOD.md) · [State checks](PROOF.md)

Each link opens the complete record including the warmup.
Visits include rejected measurements retained as NaNs. Selected sources
have magnitude scatter of at least 0.1 after skipping those measurements.

| Size | Input sources | Grouped sources | Visits | NaNs | Longest series | Selected | Host |
|---|---:|---:|---:|---:|---:|---:|---|
| [Medium](medium.json) | 22,781 | 5,138 | 331,689 | 45,596 | 298 | 3,059 | INTEL(R) XEON(R) PLATINUM 8573C |
| [Large](large.json) | 128,610 | 28,089 | 2,014,776 | 381,369 | 298 | 16,213 | AMD EPYC 7763 64-Core Processor |
| [Super](super.json) | 899,259 | 195,600 | 15,944,659 | 1,994,075 | 315 | 119,013 | AMD EPYC 7763 64-Core Processor |

Times are medians in milliseconds. Ratios are medians of twelve paired
ratios with 95% bootstrap intervals. An unstable stock repeat disqualifies
a comparison. Raw ratios remain visible for review. Decisions refer to
the original API inside a Rastropy scope. Packed uses another API and
includes sorting the reduced IDs in its callback time. Only wall times
are used for speedup claims.

## Parquet to ECSV in elapsed milliseconds

| Size | Stock | Repeat | Rastropy | Packed | Stock / Rastropy | Stock / repeat | Stock / packed | Decision |
|---|---:|---:|---:|---:|---|---|---|---|
| Medium | 696.139 | 696.187 | 340.638 | 266.391 | 2.047× [2.039, 2.054] | 1.001× [0.996, 1.009] | 2.623× [2.598, 2.630] | Faster |
| Large | 3,787.958 | 3,774.043 | 477.144 | 388.468 | 8.020× [7.879, 8.186] | 1.009× [0.995, 1.033] | 9.784× [9.646, 10.119] | Faster |
| Super | 26,826.911 | 26,691.400 | 1,594.887 | 1,469.312 | 16.886× [16.743, 16.946] | 1.006× [0.996, 1.014] | 18.220× [18.090, 18.556] | Faster |

## Parquet to ECSV in CPU milliseconds

| Size | Stock | Repeat | Rastropy | Packed | Stock / Rastropy | Stock / repeat | Stock / packed | Decision |
|---|---:|---:|---:|---:|---|---|---|---|
| Medium | 696.117 | 696.172 | 340.639 | 266.385 | 2.047× [2.039, 2.052] | 1.001× [0.996, 1.008] | 2.620× [2.598, 2.630] | Faster |
| Large | 3,787.769 | 3,773.836 | 477.118 | 388.457 | 8.021× [7.879, 8.176] | 1.009× [0.995, 1.033] | 9.784× [9.647, 10.118] | Faster |
| Super | 26,818.667 | 26,682.579 | 1,592.337 | 1,469.119 | 16.879× [16.738, 16.945] | 1.005× [0.997, 1.013] | 18.212× [18.119, 18.552] | Faster |

## Grouped standard deviation in elapsed milliseconds

| Size | Stock | Repeat | Rastropy | Packed | Stock / Rastropy | Stock / repeat | Stock / packed | Decision |
|---|---:|---:|---:|---:|---|---|---|---|
| Medium | 344.526 | 345.373 | 3.822 | 3.999 | 90.443× [88.468, 92.428] | 1.000× [0.993, 1.005] | 86.534× [84.798, 88.553] | Faster |
| Large | 2,719.905 | 2,710.450 | 19.544 | 18.238 | 140.831× [138.014, 142.916] | 1.009× [0.992, 1.044] | 149.174× [147.848, 153.711] | Faster |
| Super | 18,600.729 | 18,545.364 | 110.065 | 141.896 | 168.730× [167.541, 172.331] | 1.001× [0.989, 1.025] | 133.356× [118.409, 147.689] | Faster |

## Grouped standard deviation in CPU milliseconds

| Size | Stock | Repeat | Rastropy | Packed | Stock / Rastropy | Stock / repeat | Stock / packed | Decision |
|---|---:|---:|---:|---:|---|---|---|---|
| Medium | 344.514 | 345.356 | 3.822 | 4.001 | 90.444× [88.472, 92.428] | 1.000× [0.993, 1.005] | 86.494× [84.753, 88.514] | Faster |
| Large | 2,719.782 | 2,710.301 | 19.544 | 18.240 | 140.823× [138.008, 142.912] | 1.009× [0.992, 1.042] | 149.152× [147.848, 153.676] | Faster |
| Super | 18,596.127 | 18,542.557 | 110.065 | 141.883 | 168.707× [167.519, 172.233] | 1.001× [0.989, 1.024] | 133.314× [118.358, 147.685] | Faster |

## Where the elapsed time goes

Median elapsed milliseconds by stage. Setup includes scope entry. Output
includes selection and scope exit. Medians need not add up to the total.
Peak RSS is the highest process peak in the twelve timed visits.

| Size | Arm | Setup | Read and filter | Build and group | Scatter | Output | Peak MiB |
|---|---|---:|---:|---:|---:|---:|---:|
| Medium | stock | 0.007 | 135.078 | 89.544 | 344.526 | 127.106 | 361.1 |
| Medium | control | 0.007 | 134.541 | 89.114 | 345.373 | 126.716 | 361.1 |
| Medium | current | 66.322 | 134.209 | 5.996 | 3.822 | 130.205 | 361.1 |
| Medium | packed | 0.007 | 133.805 | 0.009 | 3.999 | 128.690 | 361.1 |
| Large | stock | 0.008 | 204.311 | 692.767 | 2,719.905 | 161.527 | 378.4 |
| Large | control | 0.008 | 204.468 | 692.249 | 2,710.450 | 160.889 | 383.2 |
| Large | current | 68.429 | 206.179 | 15.224 | 19.544 | 166.630 | 360.7 |
| Large | packed | 0.008 | 204.270 | 0.009 | 18.238 | 165.184 | 360.7 |
| Super | stock | 0.007 | 888.717 | 6,812.598 | 18,600.729 | 432.919 | 1,264.3 |
| Super | control | 0.008 | 889.891 | 6,838.728 | 18,545.364 | 430.402 | 1,246.5 |
| Super | current | 67.393 | 886.891 | 91.784 | 110.065 | 434.275 | 898.7 |
| Super | packed | 0.008 | 889.793 | 0.012 | 141.896 | 434.720 | 527.5 |

## Kepler-69 time bins

[Hosted protocol](REPLICATION.md) · [Hosted clocks](hosted.json) ·
[Hosted runner](https://github.com/BowangLan/rastropy/actions/runs/50245875828) ·
[Local protocol](BINNING.md) · [Local clocks](bins.json) ·
[Time bin revision](https://github.com/BowangLan/rastropy/tree/2be789891210dc9db453a5315d5c5fb042ae4541)

One prepared flux column. Times in milliseconds include scope entry and exit around
the complete Astropy binning call. Both local comparisons had unstable
stock repeats. Hosted results come from a separate experiment. When all retained samples in a bin
are missing, the original helper runs on that bin.

| Input | Clock | Stock | Repeat | Rastropy | Stock / Rastropy | Stock / repeat | Decision |
|---|---|---:|---:|---:|---|---|---|
| Hosted · Finite times | Elapsed | 206.839 | 207.401 | 91.889 | 2.262× [2.239, 2.276] | 0.997× [0.992, 1.001] | Faster |
| Hosted · Finite times | CPU | 206.818 | 207.367 | 91.880 | 2.262× [2.239, 2.277] | 0.997× [0.992, 1.001] | Faster |
| Hosted · Quality zero | Elapsed | 194.860 | 195.263 | 81.122 | 2.407× [2.387, 2.422] | 0.999× [0.990, 1.011] | Faster |
| Hosted · Quality zero | CPU | 194.849 | 195.236 | 81.115 | 2.407× [2.388, 2.422] | 0.999× [0.990, 1.011] | Faster |
| Local · Finite times | Elapsed | 630.837 | 642.540 | 236.747 | 2.687× [2.412, 2.860] | 0.976× [0.923, 1.023] | Unstable repeat |
| Local · Finite times | CPU | 630.523 | 642.346 | 236.681 | 2.690× [2.412, 2.861] | 0.965× [0.915, 1.021] | Unstable repeat |
| Local · Quality zero | Elapsed | 600.577 | 634.529 | 208.957 | 2.924× [2.595, 3.347] | 1.004× [0.887, 1.083] | Unstable repeat |
| Local · Quality zero | CPU | 598.236 | 613.892 | 208.478 | 2.803× [2.624, 3.115] | 0.951× [0.881, 1.078] | Unstable repeat |
