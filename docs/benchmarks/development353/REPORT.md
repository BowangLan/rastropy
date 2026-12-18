# Kepler light curves and ZTF sky maps

[Kepler protocol](METHOD.md) · [Sky map protocol](sky/METHOD.md) ·
[Evidence and assumptions](PROOF.md) · [Charts](README.md)

Stock and repeat run the original astronomy packages in separate
processes. Each host uses one logical CPU. Times are medians. Speedups
are medians of ratios within matched rounds with 95% bootstrap intervals.
An unstable repeat withholds the speed claim. Raw ratios remain visible.

[Kepler source](https://github.com/BowangLan/rastropy/tree/5de84dd602294f40c19f33278c3dc3c340026ea1) · [Hosted run](https://github.com/BowangLan/rastropy/actions/runs/50396106925)

[Sky source](https://github.com/BowangLan/rastropy/tree/0acf13490e6123a9d97e545b55cb5df3d1035db3) · [Hosted run](https://github.com/BowangLan/rastropy/actions/runs/50396782616)

## Kepler-69

Eight rounds following warmup. Only the full process clock counts
towards the ten-project comparison. The scatter group includes cell 25.
Both groups are already in the full time. Prior enables transit search,
clipping, binning, unit parsing and FITS acceleration. Current adds
`accelerate_plot_legends()`. Both use the same release wheel.

|Seconds|Stock|Repeat|Prior|Current|Stock / current|Prior / current|
|---|---:|---:|---:|---:|---|---|
|Full notebook|32.4978|32.5328|17.4152|14.1638|2.296× [2.282, 2.306]|1.229× [1.225, 1.235]|
|Five scatter cells|5.6001|5.6132|4.9012|1.8666|3.005× [2.978, 3.017]|2.622× [2.611, 2.659]|
|Masked transits|1.0441|1.0482|1.0325|0.2656|3.921× [3.889, 3.958]|3.893× [3.848, 3.912]|
|Transit searches|17.1366|17.1862|2.8108|2.7076|6.329× [5.983, 6.405]|1.033× [0.990, 1.045]|

|Task|Stock / repeat|vs stock|vs prior|
|---|---|---|---|
|Full notebook|0.999× [0.994, 1.002]|Faster|Faster|
|Five scatter cells|0.998× [0.989, 1.005]|Faster|Faster|
|Masked transits|0.992× [0.972, 1.003]|Faster|Faster|
|Transit searches|0.998× [0.994, 1.006]|Faster|Inconclusive|

[Notebook records](kepler.json) · AMD EPYC 9V74 80-Core Processor

## ZTF DR24

Twelve rounds after warmup at each size. The two smaller views sample
the same field at regular row intervals. Each worker times three tasks
separately. Every full job reads the three catalog columns, builds
the sky coordinates and projection, draws the plot and encodes the PNG.
The other two timings repeat the legend layout and test ten prepared
rectangles respectively. Current enables only the plotting scope.
CPU time and elapsed time are milliseconds. Peak process RSS includes
all operations and checks in the worker.

### Sky map to PNG

|Positions|Stock|Repeat|Current|Stock / current|Stock / repeat|Decision|
|---:|---:|---:|---:|---|---|---|
|16,384|103.9135|103.8354|98.2821|1.068× [1.057, 1.098]|1.009× [1.001, 1.026]|Faster|
|131,072|245.2941|243.9768|178.8563|1.370× [1.362, 1.383]|1.011× [0.991, 1.021]|Faster|
|899,259|1166.4498|1169.9445|666.8155|1.749× [1.746, 1.756]|0.997× [0.991, 1.000]|Faster|

|Positions|Stock CPU|Repeat CPU|Current CPU|
|---:|---:|---:|---:|
|16,384|103.8922|103.8208|98.2691|
|131,072|245.2555|243.9627|178.8230|
|899,259|1166.3601|1169.5315|666.7710|

### Legend placement

|Positions|Stock|Repeat|Current|Stock / current|Stock / repeat|Decision|
|---:|---:|---:|---:|---|---|---|
|16,384|3.9341|4.0038|1.5798|2.497× [2.480, 2.589]|0.999× [0.977, 1.007]|Faster|
|131,072|44.8667|44.1707|13.8234|3.236× [3.218, 3.305]|1.009× [1.000, 1.022]|Faster|
|899,259|330.4373|330.3597|94.4316|3.506× [3.486, 3.526]|0.997× [0.992, 1.009]|Faster|

|Positions|Stock CPU|Repeat CPU|Current CPU|
|---:|---:|---:|---:|
|16,384|3.9348|4.0043|1.5803|
|131,072|44.8663|44.1588|13.8257|
|899,259|330.4141|329.9497|94.4182|

### Ten point counts

|Positions|Stock|Repeat|Current|Stock / current|Stock / repeat|Decision|
|---:|---:|---:|---:|---|---|---|
|16,384|2.8153|2.8177|0.1043|26.983× [26.615, 28.827]|1.001× [0.983, 1.056]|Unstable|
|131,072|23.1834|23.6622|0.3938|59.084× [58.392, 59.484]|0.981× [0.964, 0.994]|Faster|
|899,259|199.9363|198.7963|2.6496|75.353× [74.611, 75.782]|1.002× [0.997, 1.012]|Faster|

|Positions|Stock CPU|Repeat CPU|Current CPU|
|---:|---:|---:|---:|
|16,384|2.8151|2.8174|0.1043|
|131,072|23.1796|23.6600|0.3935|
|899,259|199.9290|198.7787|2.6480|

### Peak memory in MiB

|Positions|Host|Stock|Repeat|Current|
|---:|---|---:|---:|---:|
|[16,384](sky/medium.json)|AMD EPYC 9V45 96-Core Processor|257.9|257.9|257.9|
|[131,072](sky/large.json)|AMD EPYC 9V45 96-Core Processor|257.6|257.6|257.6|
|[899,259](sky/super.json)|AMD EPYC 9V74 80-Core Processor|411.4|411.6|301.5|
