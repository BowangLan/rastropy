# All Quantity timings

[Guide](README.md) · [Protocol](METHOD.md) · [Source](https://github.com/BowangLan/rastropy/tree/9bd88c8d055bc0ef8c351b8ce9bf310949735225) ·
[Hosted job](https://github.com/BowangLan/rastropy/actions/runs/50655843192/job/156307471059) · [File hashes](pins.json)

One logical CPU on Intel(R) Xeon(R) 6975P-C, Linux x86-64,
Python 3.12.16, Astropy 7.2.4, NumPy 2.5.5, Rastropy 0.13.0 release.
The first hosted attempt stopped before timing because its input
directory was missing. [The fix](https://github.com/BowangLan/rastropy/commit/9bd88c8d055bc0ef8c351b8ce9bf310949735225)
creates the directory. Only the completed run is used.

A is unmodified Astropy, B enables the default collection scope,
and C opts into individual scalar acceleration as well. All times
are **milliseconds per batch**. Each method has a second worker
used solely to check repeatability. The first row is the planned
primary comparison. Collection and column cases return different objects
from the first. See [the example functions](../../../examples/quantity_scalars.py).
Click a workload for its full raw visits.

| Workload | Entries | Rounds | A ms | B ms | C ms | A/C speedup [95% interval] |
|---|---:|---:|---:|---:|---:|---:|
| [Python floats · right ascension](scalar.json) | 4,096 | 48 | 4.5985 | 5.5465 | 4.3206 | Withheld |
| [Text unit · degrees](degrees.json) | 4,096 | 48 | 10.0919 | 11.1758 | 8.6667 | Withheld |
| [NumPy float64 · right ascension](angles.json) | 65,536 | 36 | 114.7820 | 122.4633 | 98.0402 | 1.167× [1.157897, 1.180267] faster |
| [NumPy int32 · observing days](epochs.json) | 65,536 | 36 | 129.0170 | 141.5393 | 97.5145 | 1.316× [1.310289, 1.331580] faster |
| [NumPy float32 · redshifts](redshifts.json) | 4,096 | 48 | 4.4270 | 5.2926 | 4.4403 | Withheld |
| [Public literals · one pass](tiny.json) | 38 | 72 | 0.5450 | 0.6069 | 0.6372 | 0.859× [0.850438, 0.872186] slower |
| [Public literals · 108 passes](public.json) | 4,104 | 48 | 36.9266 | 38.1908 | 37.4669 | 0.986× [0.983129, 0.987261] inconclusive |
| [FITS file to separate measurements](catalog.json) | 546,856 | 24 | 1392.7467 | 1493.8797 | 1283.7684 | 1.082× [1.079463, 1.090990] faster |
| [Collect existing measurements](collect.json) | 4,096 | 48 | 6.9161 | 0.3303 | 0.3542 | 19.396× [18.974155, 19.746546] faster |
| [Make measurements and collect](packed.json) | 4,096 | 48 | 12.1327 | 6.1453 | 4.6666 | 2.599× [2.578905, 2.622392] faster |
| [Five magnitudes per object](array.json) | 4,096 | 48 | 4.9195 | 6.4039 | 5.6852 | 0.865× [0.860562, 0.870249] slower |
| [Python booleans · quality flags](flags.json) | 4,096 | 48 | 4.2525 | 5.1036 | 4.9606 | Withheld |
| [One array for a whole RA column](column.json) | 546,856 | 72 | 0.4975 | 0.5667 | 0.6084 | 0.817× [0.808230, 0.827520] slower |

## Other comparisons

Larger than one favors the denominator. The effect size is the
median of paired ratios. It can differ from the ratio of medians.
Intervals resample whole rounds. Withhold a comparison if either
method fails its repeat check.

| Workload | A/B | B/C |
|---|---:|---:|
| Python floats · right ascension | Withheld | Withheld |
| Text unit · degrees | 0.903× [0.898655, 0.909293] slower | Withheld |
| NumPy float64 · right ascension | 0.939× [0.932131, 0.947061] slower | 1.248× [1.234766, 1.259060] faster |
| NumPy int32 · observing days | 0.916× [0.908595, 0.923386] slower | 1.438× [1.429640, 1.458064] faster |
| NumPy float32 · redshifts | Withheld | 1.193× [1.186444, 1.198281] faster |
| Public literals · one pass | 0.892× [0.885614, 0.902490] slower | 0.953× [0.942582, 0.965811] inconclusive |
| Public literals · 108 passes | 0.966× [0.964880, 0.967615] inconclusive | 1.020× [1.017172, 1.022571] inconclusive |
| FITS file to separate measurements | 0.935× [0.924271, 0.936504] slower | 1.164× [1.157753, 1.171776] faster |
| Collect existing measurements | 20.932× [20.352030, 21.391199] faster | 0.947× [0.894551, 0.978199] slower |
| Make measurements and collect | 1.976× [1.969606, 1.977781] faster | 1.316× [1.309966, 1.327058] faster |
| Five magnitudes per object | Withheld | Withheld |
| Python booleans · quality flags | Withheld | 1.027× [1.023041, 1.034614] inconclusive |
| One array for a whole RA column | 0.877× [0.850522, 0.899797] slower | 0.933× [0.913745, 0.953133] slower |

## Calibration and resource use

In each cell the order is A, B, C. A repeat passes if its entire
interval lies between 0.95 and 1.05. CPU clocks and peak resident
memory include only the first worker of each pair here. RSS includes
preparation and result checks. See the raw records for repeat workers.

| Workload | Three method / repeat intervals | Median CPU ms | Peak RSS MiB |
|---|---|---:|---:|
| Python floats · right ascension | 0.932× [0.925456, 0.938870] · 0.953× [0.949379, 0.961171] · 1.119× [1.108134, 1.129380] | 4.6011 · 5.5496 · 4.3232 | 88.7 · 95.1 · 95.1 |
| Text unit · degrees | 1.005× [1.001116, 1.008891] · 0.995× [0.989559, 1.001369] · 1.058× [1.051210, 1.065928] | 10.0942 · 11.1785 · 8.6693 | 88.8 · 95.3 · 95.2 |
| NumPy float64 · right ascension | 1.040× [1.028528, 1.049898] · 0.998× [0.989371, 1.001942] · 0.980× [0.969353, 0.995297] | 114.7778 · 122.4638 · 98.0404 | 130.6 · 133.4 · 133.8 |
| NumPy int32 · observing days | 0.998× [0.989282, 1.006756] · 1.001× [0.992367, 1.005549] · 0.989× [0.982074, 0.998888] | 129.0086 · 141.5390 · 97.5147 | 130.5 · 133.5 · 133.5 |
| NumPy float32 · redshifts | 0.940× [0.935402, 0.943006] · 1.011× [1.008457, 1.015203] · 1.038× [1.028798, 1.047925] | 4.4324 · 5.2939 · 4.4428 | 89.2 · 94.8 · 95.2 |
| Public literals · one pass | 1.010× [1.000611, 1.022335] · 1.015× [1.004213, 1.027244] · 0.992× [0.976109, 1.008597] | 0.5472 · 0.6095 · 0.6394 | 88.7 · 95.1 · 95.1 |
| Public literals · 108 passes | 1.004× [1.001740, 1.005691] · 0.986× [0.984997, 0.989141] · 0.984× [0.982191, 0.985601] | 36.9275 · 38.1967 · 37.4719 | 88.6 · 95.2 · 95.2 |
| FITS file to separate measurements | 1.000× [0.992936, 1.006975] · 0.988× [0.985251, 0.994994] · 0.997× [0.990512, 1.005221] | 1392.6989 · 1493.8053 · 1283.6981 | 550.0 · 552.6 · 552.6 |
| Collect existing measurements | 1.001× [0.997533, 1.008009] · 0.994× [0.970313, 1.031283] · 0.978× [0.952403, 1.011077] | 6.9213 · 0.3339 · 0.3580 | 88.7 · 95.1 · 95.2 |
| Make measurements and collect | 0.993× [0.985575, 0.996776] · 0.964× [0.956537, 0.970095] · 0.991× [0.985354, 0.996943] | 12.1371 · 6.1489 · 4.6698 | 89.2 · 95.2 · 95.0 |
| Five magnitudes per object | 1.013× [1.009861, 1.018532] · 1.053× [1.048297, 1.056940] · 0.955× [0.952246, 0.958797] | 4.9223 · 6.4072 · 5.6883 | 89.3 · 95.2 · 95.2 |
| Python booleans · quality flags | 0.934× [0.927606, 0.936699] · 0.973× [0.969848, 0.978024] · 0.964× [0.959887, 0.967515] | 4.2557 · 5.1063 · 4.9639 | 88.8 · 94.9 · 95.2 |
| One array for a whole RA column | 1.015× [0.992321, 1.038927] · 1.008× [0.988170, 1.025097] · 0.988× [0.976883, 1.003853] | 0.5015 · 0.5707 · 0.6125 | 210.3 · 212.3 · 212.4 |
