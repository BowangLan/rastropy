# Jackknife estimates on SDSS DR12Q · local validation

[Measured source](https://github.com/BowangLan/rastropy/commit/95f48385673f1e18fbfb50c2d7c01c40b09bdbb0) ·
[Protocol](../METHOD.md) ·
[Main comparison](../results.html) · [Parity limits](../PROOF.md)

Times are medians in milliseconds per call. Ratios summarize paired
rounds and show 95% bootstrap intervals. Each size uses a separate
runner. Stream uses `np.delete` for each observation. The current
build includes entering and leaving the acceleration scope.
The first comparison includes opening the full FITS file and writing
a new ECSV table. Each remaining comparison uses a prepared sample.

## FITS through ECSV

| Sample | Rounds | Stock | Control | Stream | Current | Stock/current | Stream/current | Stock/control | vs stock | vs stream |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| medium | 16 | 2,942.590 | 2,986.506 | 1,973.301 | 190.297 | 15.350× [13.727, 17.965] | 10.925× [8.828, 12.057] | 0.995× [0.932, 1.093] | Unstable control | Unstable control |
| large | 12 | 15,888.004 | 16,318.602 | 12,593.174 | 489.382 | 33.978× [29.701, 37.807] | 26.495× [22.908, 31.714] | 0.969× [0.919, 1.025] | Unstable control | Unstable control |
| super | 8 | 51,554.985 | 52,105.129 | 43,385.056 | 1,221.339 | 41.924× [40.587, 44.323] | 34.769× [33.429, 37.355] | 1.003× [0.964, 1.015] | Faster | Faster |

## Mean

| Sample | Rounds | Stock | Control | Stream | Current | Stock/current | Stream/current | Stock/control | vs stock | vs stream |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| medium | 16 | 30.144 | 33.745 | 21.263 | 0.161 | 179.125× [158.470, 228.804] | 130.444× [127.345, 157.160] | 0.940× [0.679, 1.230] | Unstable control | Unstable control |
| large | 12 | 71.855 | 66.613 | 45.218 | 0.211 | 348.964× [287.578, 391.636] | 219.580× [186.736, 236.720] | 1.047× [0.971, 1.116] | Unstable control | Unstable control |
| super | 8 | 303.878 | 344.063 | 139.738 | 0.370 | 883.798× [706.615, 2330.090] | 373.802× [342.926, 418.560] | 0.890× [0.815, 1.612] | Unstable control | Unstable control |

## Median

| Sample | Rounds | Stock | Control | Stream | Current | Stock/current | Stream/current | Stock/control | vs stock | vs stream |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| medium | 16 | 82.437 | 81.612 | 82.619 | 0.167 | 483.229× [433.403, 563.905] | 499.746× [418.662, 645.102] | 0.991× [0.854, 1.122] | Unstable control | Unstable control |
| large | 12 | 297.784 | 324.840 | 283.258 | 0.221 | 1314.943× [1165.838, 1440.470] | 1292.112× [1148.315, 1461.380] | 0.904× [0.829, 1.029] | Unstable control | Unstable control |
| super | 8 | 1,491.393 | 1,541.527 | 1,288.507 | 0.343 | 4240.904× [3981.110, 5170.410] | 3655.136× [3570.951, 3779.631] | 0.946× [0.907, 1.056] | Unstable control | Unstable control |

## Standard deviation

| Sample | Rounds | Stock | Control | Stream | Current | Stock/current | Stream/current | Stock/control | vs stock | vs stream |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| medium | 16 | 58.085 | 59.070 | 59.603 | 1.820 | 32.798× [30.112, 36.739] | 33.070× [31.427, 35.572] | 0.995× [0.925, 1.186] | Unstable control | Unstable control |
| large | 12 | 133.673 | 145.586 | 115.708 | 6.137 | 21.649× [19.725, 23.939] | 19.381× [15.352, 22.178] | 0.983× [0.685, 1.040] | Unstable control | Unstable control |
| super | 8 | 554.550 | 540.437 | 354.832 | 35.510 | 16.331× [12.352, 19.445] | 9.566× [8.716, 10.841] | 0.970× [0.849, 1.269] | Unstable control | Unstable control |

## Peak memory

Maximum recorded worker RSS in MiB includes warmup, setup, previous
visits and checks. Values measure complete processes.

| Raw data | CPU | Stock | Control | Stream | Current |
|---|---|---:|---:|---:|---:|
| [medium](medium.json) | AMD EPYC Processor (with IBPB) | 524.3 | 524.3 | 200.5 | 202.6 |
| [large](large.json) | AMD EPYC Processor (with IBPB) | 508.0 | 507.9 | 201.9 | 203.9 |
| [super](super.json) | AMD EPYC Processor (with IBPB) | 552.7 | 552.7 | 207.3 | 209.7 |
