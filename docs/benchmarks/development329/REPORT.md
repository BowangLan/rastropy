# ZTF peak-to-peak brightness

[Measured revision](https://github.com/BowangLan/rastropy/tree/cbe299bcc30e920b47a2501d16acfe75b62f0939) ·
[Hosted jobs](https://github.com/BowangLan/rastropy/actions/runs/50278667693) ·
[Measurement protocol](METHOD.md) · [Parity](PROOF.md)

Each row uses a separate host, one logical CPU and 12 paired rounds after
a dispatch audit. Times are medians. Ratios are medians of paired ratios
with 95% bootstrap intervals. Only stable elapsed comparisons support
speedup claims. An unstable control retains the raw ratio here for audit.
Both calls are part of the complete job. The minimum always runs first.

| Size | Sources | Visits | NaNs | Selected | Host |
|---|---:|---:|---:|---:|---|
| [Medium](medium.json) | 5,138 | 331,689 | 45,596 | 2,999 | INTEL(R) XEON(R) PLATINUM 8573C |
| [Large](large.json) | 28,089 | 2,014,776 | 381,369 | 16,344 | AMD EPYC 9V74 80-Core Processor |
| [Super](super.json) | 195,600 | 15,944,659 | 1,994,075 | 121,390 | AMD EPYC 9V74 80-Core Processor |

## Parquet to ECSV · elapsed milliseconds

| Size | Astropy | Repeat | Rastropy | Astropy / repeat | Astropy / Rastropy | Decision |
|---|---:|---:|---:|---|---|---|
| Medium | 711.411 | 712.016 | 352.870 | 0.997× [0.992, 1.009] | 2.015× [1.997, 2.027] | Faster |
| Large | 2,484.720 | 2,499.807 | 405.823 | 0.997× [0.980, 1.008] | 6.164× [6.024, 6.323] | Faster |
| Super | 19,182.282 | 19,255.905 | 1,482.597 | 1.004× [0.990, 1.011] | 12.840× [12.613, 13.464] | Faster |

## Grouped minimum · elapsed milliseconds

| Size | Astropy | Repeat | Rastropy | Astropy / repeat | Astropy / Rastropy | Decision |
|---|---:|---:|---:|---|---|---|
| Medium | 176.662 | 175.031 | 3.071 | 1.002× [0.988, 1.015] | 57.530× [56.295, 58.284] | Faster |
| Large | 791.384 | 796.783 | 11.861 | 0.997× [0.979, 1.008] | 66.225× [65.563, 67.330] | Faster |
| Super | 5,894.578 | 5,835.786 | 66.693 | 1.001× [0.999, 1.021] | 87.350× [84.425, 89.379] | Faster |

## Grouped maximum · elapsed milliseconds

| Size | Astropy | Repeat | Rastropy | Astropy / repeat | Astropy / Rastropy | Decision |
|---|---:|---:|---:|---|---|---|
| Medium | 174.701 | 175.561 | 2.396 | 0.996× [0.986, 1.002] | 72.839× [71.982, 73.787] | Faster |
| Large | 793.778 | 793.209 | 9.064 | 1.002× [0.987, 1.008] | 87.948× [85.041, 89.817] | Faster |
| Super | 5,910.309 | 5,854.277 | 67.491 | 1.000× [0.963, 1.021] | 87.433× [83.635, 88.700] | Faster |

## Parquet to ECSV · CPU milliseconds

| Size | Astropy | Repeat | Rastropy | Astropy / repeat | Astropy / Rastropy | Decision |
|---|---:|---:|---:|---|---|---|
| Medium | 711.388 | 711.949 | 352.843 | 0.997× [0.992, 1.006] | 2.015× [1.997, 2.026] | Faster |
| Large | 2,484.547 | 2,499.636 | 405.804 | 0.997× [0.980, 1.008] | 6.164× [6.024, 6.322] | Faster |
| Super | 19,175.595 | 19,246.863 | 1,481.239 | 1.004× [0.990, 1.011] | 12.838× [12.610, 13.463] | Faster |

## Grouped minimum · CPU milliseconds

| Size | Astropy | Repeat | Rastropy | Astropy / repeat | Astropy / Rastropy | Decision |
|---|---:|---:|---:|---|---|---|
| Medium | 176.659 | 175.017 | 3.071 | 1.002× [0.988, 1.015] | 57.538× [56.300, 58.298] | Faster |
| Large | 791.322 | 796.759 | 11.855 | 0.997× [0.982, 1.007] | 66.223× [65.550, 67.321] | Faster |
| Super | 5,892.437 | 5,831.222 | 66.674 | 1.002× [0.999, 1.021] | 87.343× [84.409, 89.364] | Faster |

## Grouped maximum · CPU milliseconds

| Size | Astropy | Repeat | Rastropy | Astropy / repeat | Astropy / Rastropy | Decision |
|---|---:|---:|---:|---|---|---|
| Medium | 174.685 | 175.557 | 2.395 | 0.996× [0.986, 1.002] | 72.840× [71.991, 73.795] | Faster |
| Large | 793.723 | 793.156 | 9.064 | 1.002× [0.987, 1.009] | 87.941× [85.035, 89.816] | Faster |
| Super | 5,909.152 | 5,850.473 | 67.489 | 1.000× [0.963, 1.022] | 87.417× [83.638, 88.685] | Faster |

## Where the scoped job spends time

Median elapsed milliseconds per stage. Read includes quality filtering.
Group includes table construction. Export includes subtraction, selection
and scope exit. The total also includes scope entry. Medians need not add.

| Size | Read | Group | Minimum | Maximum | Export | Total |
|---|---:|---:|---:|---:|---:|---:|
| Medium | 137.606 | 6.211 | 3.071 | 2.396 | 134.453 | 352.870 |
| Large | 175.251 | 13.254 | 11.861 | 9.064 | 135.368 | 405.823 |
| Super | 827.468 | 93.289 | 66.693 | 67.491 | 363.693 | 1,482.597 |

## Packed input

The optional LightCurves API keeps each object ID once. It has a
different interface and is excluded from the Astropy method charts.
The ratios below compare the complete job with the original table job.
The repeat test is the same as for the complete job above.

| Size | Packed wall ms | Astropy / packed | Decision | Packed CPU ms |
|---|---:|---|---|---:|
| Medium | 276.661 | 2.571× [2.547, 2.582] | Faster | 276.640 |
| Large | 328.887 | 7.590× [7.452, 7.636] | Faster | 328.846 |
| Super | 1,299.724 | 14.507× [14.089, 14.990] | Faster | 1,299.563 |

## Peak RSS in MiB

Maximum over the twelve timed processes in each arm, including setup and
post-run validation. The dispatch audit is excluded.

| Size | Astropy | Repeat | Rastropy | Packed |
|---|---:|---:|---:|---:|
| Medium | 361.6 | 361.6 | 361.6 | 361.6 |
| Large | 379.6 | 379.2 | 361.5 | 361.5 |
| Super | 1,265.6 | 1,265.2 | 899.6 | 527.7 |
