# SDSS redshifts with Astropy and Rastropy

[Charts](README.md) · [Design and inputs](METHOD.md) · [Numerical checks](PROOF.md)
· [Measured revision](https://github.com/BowangLan/rastropy/tree/d622a4c5cda5bdbbf7ef3ff258113ca491698cbe) · [Run](https://github.com/BowangLan/rastropy/actions/runs/50599140839)

**Read the file job first.** It includes reading FITS, filtering,
model construction, all three calculations, writing and scope setup.
The three method rows measure calls during the calculation. They are
already included. All 304 timed visits and 20 warm-ups matched the
[reference outputs](reference.jsonl).

Times are medians in milliseconds. A speedup is the median of ratios
within the same round. The brackets give the 95% paired bootstrap
interval. A noisy stock repeat outside 0.95–1.05 withholds a verdict.
A gain needs a median above 1.05 and lower bound above 1. For 100×
the lower bound must reach 100. Different medians may give a slightly
different ratio. The original process is always the baseline.

The grouped control uses original Astropy on sorted distinct redshifts.
It includes sorting and restoring order in both combined clocks. In
the CPU diagnostic table its three method calls operate on fewer
elements. Compare the grouped and direct strategies only on the two
combined clocks. The extra column **Grouped / Rust** shows the speedup
that remains when starting from explicit grouping.

One logical CPU (0) on Intel(R) Xeon(R) 6975P-C, Linux x86-64,
Python 3.12.16, Astropy 7.2.4, NumPy 2.5.5 and SciPy 1.18.1.
The input pages have been accessed before timing. Process peak RSS
includes prior checks, imports and mapped files. Timings and intervals
describe the observed runs on this host.

## DR12 prefix · 16,384 rows

`Z_PIPE` · 16,362 distinct (99.87%) · [20 rounds](standard.json)

| Elapsed ms | Astropy | Repeat | Rastropy | Speedup | Stock / repeat | Result |
|---|---:|---:|---:|---:|---:|---|
| FITS → FITS | 248.126 | 247.647 | 49.042 | 5.059× [4.962, 5.111] | 1.003× [0.998, 1.005] | Faster |
| Three calculations | 216.329 | 216.227 | 17.338 | 12.473× [12.453, 12.493] | 1.001× [0.997, 1.002] | Faster |
| lookback_time | 82.299 | 81.692 | 4.798 | 17.126× [17.083, 17.227] | 1.005× [1.004, 1.011] | Faster |
| comoving_distance | 42.896 | 43.122 | 5.019 | 8.541× [8.530, 8.592] | 0.997× [0.991, 1.000] | Faster |
| absorption_distance | 90.907 | 91.373 | 7.508 | 12.109× [12.097, 12.168] | 0.996× [0.993, 1.002] | Faster |

| Elapsed ms | Astropy | Grouped | Rastropy | Stock / grouped | Grouped / Rust |
|---|---:|---:|---:|---|---|
| FITS → FITS | 248.126 | 247.376 | 49.042 | 1.005× [1.000, 1.007] · Inconclusive | 5.022× [4.962, 5.110] · Faster |
| Three calculations | 216.329 | 215.897 | 17.338 | 1.002× [0.998, 1.005] · Inconclusive | 12.451× [12.429, 12.478] · Faster |

| CPU ms | Astropy | Repeat | Grouped | Rastropy | Stock / Rust |
|---|---:|---:|---:|---:|---|
| FITS → FITS | 248.120 | 247.634 | 247.369 | 49.041 | 5.060× [4.962, 5.111] |
| Three calculations | 216.322 | 216.226 | 215.895 | 17.339 | 12.472× [12.452, 12.492] |
| lookback_time | 82.297 | 81.690 | 81.293 | 4.800 | 17.121× [17.078, 17.221] |
| comoving_distance | 42.896 | 43.123 | 43.058 | 5.020 | 8.540× [8.528, 8.591] |
| absorption_distance | 90.907 | 91.366 | 90.911 | 7.509 | 12.108× [12.095, 12.167] |

## DR12 visual · 324,424 rows

`Z_VI` · 4,835 distinct (1.49%) · [16 rounds](visual.json)

| Elapsed ms | Astropy | Repeat | Rastropy | Speedup | Stock / repeat | Result |
|---|---:|---:|---:|---:|---:|---|
| FITS → FITS | 4,363.816 | 4,410.907 | 86.034 | 50.767× [50.464, 51.338] | 0.989× [0.986, 0.992] | Faster |
| Three calculations | 4,292.908 | 4,340.123 | 11.659 | 367.954× [367.245, 369.273] | 0.989× [0.986, 0.992] | Faster |
| lookback_time | 1,619.111 | 1,619.028 | 3.305 | 490.287× [481.440, 495.078] | 1.002× [0.999, 1.004] | Faster |
| comoving_distance | 859.234 | 858.934 | 3.993 | 215.101× [214.223, 215.974] | 0.999× [0.994, 1.002] | Faster |
| absorption_distance | 1,809.288 | 1,860.340 | 4.325 | 419.805× [414.818, 420.893] | 0.973× [0.969, 0.976] | Faster |

| Elapsed ms | Astropy | Grouped | Rastropy | Stock / grouped | Grouped / Rust |
|---|---:|---:|---:|---|---|
| FITS → FITS | 4,363.816 | 151.564 | 86.034 | 28.758× [28.688, 28.956] · Faster | 1.763× [1.749, 1.772] · Faster |
| Three calculations | 4,292.908 | 77.751 | 11.659 | 55.224× [54.939, 55.415] · Faster | 6.677× [6.646, 6.707] · Faster |

| CPU ms | Astropy | Repeat | Grouped | Rastropy | Stock / Rust |
|---|---:|---:|---:|---:|---|
| FITS → FITS | 4,363.643 | 4,410.733 | 151.565 | 86.035 | 50.764× [50.461, 51.332] |
| Three calculations | 4,292.736 | 4,339.955 | 77.750 | 11.661 | 367.900× [367.176, 369.208] |
| lookback_time | 1,619.060 | 1,618.965 | 25.828 | 3.307 | 489.927× [481.091, 494.728] |
| comoving_distance | 859.199 | 858.902 | 13.616 | 3.995 | 214.996× [214.116, 215.868] |
| absorption_distance | 1,809.208 | 1,860.248 | 26.852 | 4.326 | 419.636× [414.673, 420.739] |

## DR12 pipeline · 324,424 rows

`Z_PIPE` · 316,538 distinct (97.57%) · [16 rounds](pipeline.json)

| Elapsed ms | Astropy | Repeat | Rastropy | Speedup | Stock / repeat | Result |
|---|---:|---:|---:|---:|---:|---|
| FITS → FITS | 4,379.154 | 4,403.422 | 410.886 | 10.659× [10.626, 10.677] | 0.995× [0.994, 0.998] | Faster |
| Three calculations | 4,304.762 | 4,329.237 | 335.720 | 12.834× [12.799, 12.844] | 0.995× [0.993, 0.997] | Faster |
| lookback_time | 1,623.986 | 1,624.128 | 91.147 | 17.798× [17.774, 17.834] | 1.000× [0.998, 1.002] | Faster |
| comoving_distance | 865.430 | 876.160 | 97.201 | 8.896× [8.888, 8.948] | 0.991× [0.986, 0.993] | Faster |
| absorption_distance | 1,814.827 | 1,827.568 | 147.323 | 12.316× [12.300, 12.336] | 0.994× [0.992, 0.995] | Faster |

| Elapsed ms | Astropy | Grouped | Rastropy | Stock / grouped | Grouped / Rust |
|---|---:|---:|---:|---|---|
| FITS → FITS | 4,379.154 | 4,277.583 | 410.886 | 1.025× [1.023, 1.026] · Inconclusive | 10.409× [10.383, 10.418] · Faster |
| Three calculations | 4,304.762 | 4,203.996 | 335.720 | 1.025× [1.023, 1.026] · Inconclusive | 12.525× [12.487, 12.535] · Faster |

| CPU ms | Astropy | Repeat | Grouped | Rastropy | Stock / Rust |
|---|---:|---:|---:|---:|---|
| FITS → FITS | 4,378.987 | 4,403.267 | 4,277.434 | 410.868 | 10.659× [10.625, 10.676] |
| Three calculations | 4,304.604 | 4,329.084 | 4,203.849 | 335.701 | 12.834× [12.799, 12.844] |
| lookback_time | 1,623.932 | 1,624.065 | 1,576.880 | 91.146 | 17.797× [17.773, 17.833] |
| comoving_distance | 865.406 | 876.137 | 841.236 | 97.202 | 8.895× [8.888, 8.948] |
| absorption_distance | 1,814.764 | 1,827.507 | 1,769.919 | 147.317 | 12.316× [12.300, 12.336] |

## DR16 main · 750,140 rows

`Z` · 424,948 distinct (56.65%) · [12 rounds](large.json)

| Elapsed ms | Astropy | Repeat | Rastropy | Speedup | Stock / repeat | Result |
|---|---:|---:|---:|---:|---:|---|
| FITS → FITS | 10,268.336 | 10,185.691 | 666.366 | 15.383× [15.355, 15.475] | 1.008× [1.000, 1.010] | Faster |
| Three calculations | 10,097.821 | 10,019.307 | 494.002 | 20.393× [20.346, 20.486] | 1.008× [1.000, 1.010] | Faster |
| lookback_time | 3,792.565 | 3,779.870 | 135.426 | 27.940× [27.916, 28.011] | 1.002× [0.998, 1.006] | Faster |
| comoving_distance | 2,010.852 | 2,012.576 | 143.059 | 14.071× [14.004, 14.112] | 1.001× [0.996, 1.007] | Faster |
| absorption_distance | 4,287.734 | 4,235.726 | 215.167 | 19.850× [19.823, 19.951] | 1.011× [1.005, 1.018] | Faster |

| Elapsed ms | Astropy | Grouped | Rastropy | Stock / grouped | Grouped / Rust |
|---|---:|---:|---:|---|---|
| FITS → FITS | 10,268.336 | 5,866.441 | 666.366 | 1.747× [1.738, 1.753] · Faster | 8.870× [8.756, 8.894] · Faster |
| Three calculations | 10,097.821 | 5,695.988 | 494.002 | 1.768× [1.759, 1.776] · Faster | 11.547× [11.499, 11.611] · Faster |

| CPU ms | Astropy | Repeat | Grouped | Rastropy | Stock / Rust |
|---|---:|---:|---:|---:|---|
| FITS → FITS | 10,267.774 | 10,185.264 | 5,866.121 | 666.340 | 15.383× [15.355, 15.475] |
| Three calculations | 10,097.339 | 10,018.883 | 5,695.690 | 493.964 | 20.393× [20.347, 20.486] |
| lookback_time | 3,792.409 | 3,779.692 | 2,127.893 | 135.418 | 27.939× [27.916, 28.010] |
| comoving_distance | 2,010.302 | 2,012.476 | 1,136.065 | 143.054 | 14.070× [14.003, 14.112] |
| absorption_distance | 4,287.533 | 4,235.528 | 2,387.442 | 215.159 | 19.851× [19.823, 19.951] |

## DR16 superset · 1,158,118 rows

`Z_PIPE` · 1,115,169 distinct (96.29%) · [12 rounds](super.json)

| Elapsed ms | Astropy | Repeat | Rastropy | Speedup | Stock / repeat | Result |
|---|---:|---:|---:|---:|---:|---|
| FITS → FITS | 15,730.535 | 15,778.600 | 1,452.453 | 10.826× [10.804, 10.875] | 0.999× [0.995, 1.000] | Faster |
| Three calculations | 15,471.503 | 15,530.836 | 1,196.677 | 12.929× [12.903, 12.965] | 1.000× [0.995, 1.000] | Faster |
| lookback_time | 5,839.965 | 5,849.000 | 325.773 | 17.912× [17.862, 17.979] | 0.999× [0.995, 1.001] | Faster |
| comoving_distance | 3,091.042 | 3,117.270 | 345.709 | 8.955× [8.926, 8.982] | 0.995× [0.989, 0.997] | Faster |
| absorption_distance | 6,531.982 | 6,541.453 | 525.172 | 12.436× [12.412, 12.464] | 0.998× [0.996, 1.001] | Faster |

| Elapsed ms | Astropy | Grouped | Rastropy | Stock / grouped | Grouped / Rust |
|---|---:|---:|---:|---|---|
| FITS → FITS | 15,730.535 | 15,204.130 | 1,452.453 | 1.033× [1.030, 1.037] · Inconclusive | 10.496× [10.452, 10.516] · Faster |
| Three calculations | 15,471.503 | 14,952.167 | 1,196.677 | 1.034× [1.031, 1.038] · Inconclusive | 12.500× [12.465, 12.536] · Faster |

| CPU ms | Astropy | Repeat | Grouped | Rastropy | Stock / Rust |
|---|---:|---:|---:|---:|---|
| FITS → FITS | 15,727.862 | 15,778.023 | 15,203.525 | 1,452.377 | 10.825× [10.804, 10.875] |
| Three calculations | 15,470.465 | 15,530.133 | 14,951.569 | 1,196.618 | 12.929× [12.903, 12.965] |
| lookback_time | 5,839.724 | 5,848.762 | 5,609.412 | 325.761 | 17.912× [17.862, 17.978] |
| comoving_distance | 3,090.917 | 3,117.144 | 3,024.126 | 345.701 | 8.955× [8.927, 8.981] |
| absorption_distance | 6,531.760 | 6,541.185 | 6,252.972 | 525.156 | 12.435× [12.412, 12.464] |

## Resources and saved files

| Sample | Astropy MiB | Repeat MiB | Grouped MiB | Rastropy MiB | FITS bytes |
|---|---:|---:|---:|---:|---:|
| DR12 prefix | 249.1 | 249.2 | 249.5 | 251.1 | 861,120 |
| DR12 visual | 268.0 | 268.1 | 264.9 | 267.1 | 16,879,680 |
| DR12 pipeline | 268.1 | 268.1 | 272.0 | 267.2 | 16,879,680 |
| DR16 main | 1,803.7 | 1,803.9 | 1,804.3 | 1,801.8 | 39,018,240 |
| DR16 superset | 2,549.9 | 2,549.8 | 2,550.1 | 2,548.4 | 60,232,320 |

[Run and binary identifiers](pins.json) · [Record verifier](verify.py)
· [Project tally](../../workflow-timings.md)

The two full DR12 runs cover identical spectra with different measured
redshifts. Changes in the physical values and the number of repeated
values both affect the timing. There is no population extrapolation.
