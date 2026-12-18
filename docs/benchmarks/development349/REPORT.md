# FITS input and output in the SDSS catalog job

[Source](https://github.com/BowangLan/rastropy/tree/901385d2516a529ca06146e35954ee4cfa1e6ae3) ·
[Four jobs](https://github.com/BowangLan/rastropy/actions/runs/50378364211) ·
[Protocol](METHOD.md) · [Correctness and limitations](PROOF.md)

Stock and Repeat are Astropy. Prior and Current use the same Rust row
lookup, slicing and FITS packing. Current also checks for empty masks
and avoids duplicate field copies on release. The 4,231,320-row case
only reads and rewrites the file. All other jobs include indexing and
selection by name.

Times are median milliseconds. Ratios are medians of 32 pairs, with
95% intervals from resampling rounds within four fixed hosts. A control
interval outside 0.95–1.05 suppresses both speedups for that row.

## Elapsed time

| Rows | Stage | Stock | Repeat | Prior | Current | Stock / Repeat |
|---:|---|---:|---:|---:|---:|---|
| 10,000 | Read FITS | 3.205 | 3.208 | 3.251 | 3.346 | 0.991× [0.978, 1.014] |
| 10,000 | Build index | 0.330 | 0.343 | 0.341 | 0.352 | 1.001× [0.974, 1.022] |
| 10,000 | Table.loc | 220.520 | 220.841 | 1.517 | 1.493 | 0.999× [0.993, 1.002] |
| 10,000 | Write FITS | 5.385 | 5.393 | 3.249 | 3.253 | 0.996× [0.987, 1.007] |
| 10,000 | FITS to FITS | 229.362 | 229.965 | 8.394 | 8.466 | 0.998× [0.993, 1.001] |
| 105,783 | Read FITS | 6.442 | 6.411 | 6.402 | 5.687 | 1.007× [0.998, 1.017] |
| 105,783 | Build index | 2.347 | 2.394 | 2.341 | 2.716 | 1.010× [1.003, 1.014] |
| 105,783 | Table.loc | 2378.024 | 2385.170 | 11.304 | 11.471 | 1.000× [0.997, 1.003] |
| 105,783 | Write FITS | 25.665 | 25.636 | 9.510 | 8.967 | 1.002× [0.998, 1.008] |
| 105,783 | FITS to FITS | 2413.487 | 2419.552 | 29.603 | 28.804 | 1.000× [0.997, 1.004] |
| 528,915 | Read FITS | 21.500 | 21.622 | 21.641 | 18.741 | 0.999× [0.995, 1.011] |
| 528,915 | Build index | 10.686 | 10.488 | 10.591 | 12.312 | 0.995× [0.987, 1.005] |
| 528,915 | Table.loc | 2933.959 | 2921.855 | 39.803 | 42.161 | 1.001× [0.996, 1.006] |
| 528,915 | Write FITS | 117.442 | 116.581 | 57.017 | 51.109 | 1.003× [0.996, 1.010] |
| 528,915 | FITS to FITS | 3086.526 | 3069.862 | 130.006 | 124.446 | 1.001× [0.995, 1.006] |
| 4,231,320 | Read FITS | 186.416 | 183.021 | 184.556 | 123.034 | 0.999× [0.994, 1.011] |
| 4,231,320 | Write FITS | 1502.129 | 1489.661 | 684.311 | 619.697 | 1.001× [1.000, 1.002] |
| 4,231,320 | FITS to FITS | 1685.853 | 1673.000 | 868.779 | 742.676 | 1.001× [0.999, 1.003] |

| Rows | Stage | Stock / Current | Prior / Current | Verdicts |
|---:|---|---|---|---|
| 10,000 | Read FITS | 0.962× [0.946, 0.974] | 0.975× [0.956, 0.982] | Inconclusive / Inconclusive |
| 10,000 | Build index | 0.972× [0.935, 0.987] | 0.969× [0.935, 1.002] | Inconclusive / Inconclusive |
| 10,000 | Table.loc | 151.229× [148.395, 153.233] | 1.006× [0.975, 1.023] | Faster / Inconclusive |
| 10,000 | Write FITS | 1.588× [1.580, 1.627] | 1.002× [0.995, 1.011] | Faster / Inconclusive |
| 10,000 | FITS to FITS | 27.651× [27.486, 27.847] | 0.990× [0.975, 0.999] | Faster / Inconclusive |
| 105,783 | Read FITS | 1.102× [1.081, 1.122] | 1.095× [1.072, 1.113] | Faster / Faster |
| 105,783 | Build index | 0.907× [0.873, 0.952] | 0.904× [0.871, 0.922] | Slower / Slower |
| 105,783 | Table.loc | 219.463× [214.883, 221.217] | 1.011× [0.987, 1.035] | Faster / Inconclusive |
| 105,783 | Write FITS | 2.738× [2.657, 2.764] | 1.063× [1.051, 1.069] | Faster / Faster |
| 105,783 | FITS to FITS | 87.334× [86.083, 89.390] | 1.031× [1.015, 1.039] | Faster / Inconclusive |
| 528,915 | Read FITS | 1.160× [1.150, 1.180] | 1.159× [1.155, 1.169] | Faster / Faster |
| 528,915 | Build index | 0.974× [0.941, 0.982] | 0.963× [0.945, 0.980] | Inconclusive / Inconclusive |
| 528,915 | Table.loc | 73.203× [70.697, 74.448] | 0.976× [0.927, 0.995] | Faster / Inconclusive |
| 528,915 | Write FITS | 2.359× [2.299, 2.415] | 1.110× [1.103, 1.132] | Faster / Faster |
| 528,915 | FITS to FITS | 26.525× [25.514, 26.777] | 1.054× [1.031, 1.066] | Faster / Faster |
| 4,231,320 | Read FITS | 1.450× [1.440, 1.462] | 1.446× [1.440, 1.463] | Faster / Faster |
| 4,231,320 | Write FITS | 2.419× [2.400, 2.444] | 1.102× [1.099, 1.108] | Faster / Faster |
| 4,231,320 | FITS to FITS | 2.266× [2.257, 2.281] | 1.163× [1.160, 1.168] | Faster / Faster |

## Process CPU time

| Rows | Stage | Stock | Repeat | Prior | Current | Stock / Repeat |
|---:|---|---:|---:|---:|---:|---|
| 10,000 | Read FITS | 3.205 | 3.212 | 3.240 | 3.346 | 0.990× [0.978, 1.015] |
| 10,000 | Build index | 0.331 | 0.343 | 0.342 | 0.352 | 1.001× [0.974, 1.022] |
| 10,000 | Table.loc | 220.508 | 220.835 | 1.518 | 1.494 | 0.999× [0.992, 1.001] |
| 10,000 | Write FITS | 5.388 | 5.395 | 3.251 | 3.247 | 0.996× [0.987, 1.007] |
| 10,000 | FITS to FITS | 229.350 | 229.951 | 8.382 | 8.457 | 0.998× [0.992, 1.001] |
| 105,783 | Read FITS | 6.442 | 6.410 | 6.401 | 5.686 | 1.005× [0.998, 1.017] |
| 105,783 | Build index | 2.349 | 2.395 | 2.342 | 2.717 | 1.010× [1.003, 1.014] |
| 105,783 | Table.loc | 2377.873 | 2385.015 | 11.305 | 11.472 | 1.000× [0.997, 1.003] |
| 105,783 | Write FITS | 25.668 | 25.639 | 9.511 | 8.969 | 1.001× [0.997, 1.006] |
| 105,783 | FITS to FITS | 2413.086 | 2419.388 | 29.601 | 28.801 | 1.000× [0.997, 1.003] |
| 528,915 | Read FITS | 21.500 | 21.614 | 21.641 | 18.741 | 0.999× [0.995, 1.012] |
| 528,915 | Build index | 10.683 | 10.485 | 10.593 | 12.314 | 0.995× [0.986, 1.005] |
| 528,915 | Table.loc | 2933.776 | 2921.634 | 39.806 | 42.165 | 1.001× [0.995, 1.006] |
| 528,915 | Write FITS | 117.437 | 116.579 | 57.010 | 51.112 | 1.003× [0.996, 1.010] |
| 528,915 | FITS to FITS | 3085.611 | 3069.617 | 129.993 | 124.443 | 1.001× [0.995, 1.006] |
| 4,231,320 | Read FITS | 186.402 | 183.005 | 184.556 | 123.028 | 0.999× [0.994, 1.011] |
| 4,231,320 | Write FITS | 1502.045 | 1489.424 | 684.278 | 619.645 | 1.001× [1.000, 1.002] |
| 4,231,320 | FITS to FITS | 1685.748 | 1672.752 | 868.736 | 742.616 | 1.001× [0.999, 1.003] |

| Rows | Stage | Stock / Current | Prior / Current | Verdicts |
|---:|---|---|---|---|
| 10,000 | Read FITS | 0.962× [0.946, 0.974] | 0.975× [0.956, 0.982] | Inconclusive / Inconclusive |
| 10,000 | Build index | 0.972× [0.935, 0.987] | 0.968× [0.935, 1.001] | Inconclusive / Inconclusive |
| 10,000 | Table.loc | 151.095× [148.282, 153.129] | 1.005× [0.976, 1.023] | Faster / Inconclusive |
| 10,000 | Write FITS | 1.588× [1.580, 1.630] | 1.002× [0.995, 1.011] | Faster / Inconclusive |
| 10,000 | FITS to FITS | 27.656× [27.492, 27.853] | 0.990× [0.975, 0.999] | Faster / Inconclusive |
| 105,783 | Read FITS | 1.100× [1.081, 1.122] | 1.095× [1.072, 1.113] | Faster / Faster |
| 105,783 | Build index | 0.907× [0.873, 0.952] | 0.900× [0.871, 0.922] | Slower / Slower |
| 105,783 | Table.loc | 219.297× [214.827, 221.171] | 1.011× [0.987, 1.035] | Faster / Inconclusive |
| 105,783 | Write FITS | 2.726× [2.646, 2.759] | 1.063× [1.050, 1.069] | Faster / Faster |
| 105,783 | FITS to FITS | 87.878× [86.084, 89.555] | 1.031× [1.015, 1.039] | Faster / Inconclusive |
| 528,915 | Read FITS | 1.160× [1.150, 1.177] | 1.159× [1.155, 1.169] | Faster / Faster |
| 528,915 | Build index | 0.974× [0.941, 0.982] | 0.963× [0.945, 0.980] | Inconclusive / Inconclusive |
| 528,915 | Table.loc | 73.174× [70.688, 74.438] | 0.976× [0.927, 0.994] | Faster / Inconclusive |
| 528,915 | Write FITS | 2.359× [2.299, 2.415] | 1.113× [1.103, 1.131] | Faster / Faster |
| 528,915 | FITS to FITS | 26.525× [25.699, 26.776] | 1.055× [1.033, 1.066] | Faster / Faster |
| 4,231,320 | Read FITS | 1.450× [1.440, 1.462] | 1.446× [1.440, 1.463] | Faster / Faster |
| 4,231,320 | Write FITS | 2.419× [2.399, 2.443] | 1.102× [1.099, 1.108] | Faster / Faster |
| 4,231,320 | FITS to FITS | 2.266× [2.257, 2.281] | 1.163× [1.160, 1.170] | Faster / Faster |

## Host medians

Elapsed milliseconds for the full job. Peak process RSS includes input
preparation, all arms and verification.

| Host | Rows | Stock | Repeat | Prior | Current | Peak MiB |
|---|---:|---:|---:|---:|---:|---:|
| [0](host0.json) INTEL(R) XEON(R) PLATINUM 8573C | 10,000 | 310.170 | 314.428 | 10.882 | 11.106 | 94.0 |
| [0](host0.json) INTEL(R) XEON(R) PLATINUM 8573C | 105,783 | 3216.631 | 3206.793 | 38.202 | 36.934 | 138.1 |
| [0](host0.json) INTEL(R) XEON(R) PLATINUM 8573C | 528,915 | 4135.601 | 4130.953 | 155.456 | 148.374 | 326.6 |
| [0](host0.json) INTEL(R) XEON(R) PLATINUM 8573C | 4,231,320 | 2099.148 | 2116.821 | 988.157 | 848.113 | 1104.1 |
| [1](host1.json) Intel(R) Xeon(R) 6975P-C | 10,000 | 229.667 | 230.445 | 9.071 | 9.030 | 94.0 |
| [1](host1.json) Intel(R) Xeon(R) 6975P-C | 105,783 | 2422.813 | 2426.716 | 33.034 | 32.030 | 137.2 |
| [1](host1.json) Intel(R) Xeon(R) 6975P-C | 528,915 | 3148.621 | 3167.402 | 142.701 | 136.351 | 326.6 |
| [1](host1.json) Intel(R) Xeon(R) 6975P-C | 4,231,320 | 1803.213 | 1798.945 | 942.136 | 794.372 | 1104.3 |
| [2](host2.json) AMD EPYC 9V45 96-Core Processor | 10,000 | 163.422 | 164.694 | 5.976 | 6.059 | 93.8 |
| [2](host2.json) AMD EPYC 9V45 96-Core Processor | 105,783 | 1725.397 | 1720.536 | 17.677 | 17.566 | 137.0 |
| [2](host2.json) AMD EPYC 9V45 96-Core Processor | 528,915 | 2237.772 | 2240.529 | 90.207 | 87.493 | 326.5 |
| [2](host2.json) AMD EPYC 9V45 96-Core Processor | 4,231,320 | 750.727 | 746.989 | 471.225 | 425.929 | 1104.0 |
| [3](host3.json) Intel(R) Xeon(R) 6975P-C | 10,000 | 229.117 | 229.099 | 7.812 | 8.144 | 94.0 |
| [3](host3.json) Intel(R) Xeon(R) 6975P-C | 105,783 | 2393.414 | 2399.490 | 27.141 | 26.500 | 137.3 |
| [3](host3.json) Intel(R) Xeon(R) 6975P-C | 528,915 | 3004.670 | 2991.414 | 116.255 | 107.468 | 326.6 |
| [3](host3.json) Intel(R) Xeon(R) 6975P-C | 4,231,320 | 1590.534 | 1576.289 | 813.347 | 697.232 | 1104.3 |
