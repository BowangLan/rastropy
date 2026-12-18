# SDSS name selection and row gathering

[Four jobs](https://github.com/BowangLan/rastropy/actions/runs/50312059564) ·
[Measured code](https://github.com/BowangLan/rastropy/tree/fa6c3e7c4f61132df425d05dd0fa69ed4aaf5d71) ·
[Method](METHOD.md) · [Parity and assumptions](PROOF.md)

All times are medians in milliseconds. Lookup uses only the previous
name-search scope. Manual also converts the position list to an array
and enables the array relabeler. Rastropy takes the original list.
The lookup and gather times are parts of selection. The FITS job also
reads the table, builds the index and writes the file.

Speedups are medians of 40 paired ratios with 95% intervals conditional
on these four hosts. A ratio above one favors the last column of times.
The control measures stock against a second stock run. A failed control
suppresses all speedups for that task. Decisions follow the same order
as the three ratios. The manual comparison uses edited caller code.

## Elapsed time

| Rows | Task | Stock | Repeat | Lookup | Manual | Rastropy | Stock / repeat |
|---:|---|---:|---:|---:|---:|---:|---|
| 10,000 | Look up names | 194.956 | 207.931 | 1.533 | 1.530 | 1.555 | 1.000× [0.998, 1.004] |
| 10,000 | Gather rows | 10.272 | 9.090 | 8.590 | 1.139 | 1.074 | 1.003× [0.990, 1.014] |
| 10,000 | Select by name | 204.408 | 217.286 | 10.121 | 2.652 | 2.612 | 1.000× [0.998, 1.005] |
| 10,000 | FITS to FITS | 212.687 | 225.921 | 17.906 | 10.143 | 10.412 | 1.000× [0.998, 1.004] |
| 105,783 | Look up names | 2100.671 | 2083.197 | 23.513 | 23.065 | 23.053 | 1.000× [0.996, 1.003] |
| 105,783 | Gather rows | 118.564 | 120.326 | 116.464 | 11.634 | 10.938 | 1.010× [0.990, 1.039] |
| 105,783 | Select by name | 2217.878 | 2216.608 | 141.647 | 36.499 | 34.146 | 1.001× [0.995, 1.004] |
| 105,783 | FITS to FITS | 2238.957 | 2238.469 | 162.364 | 58.402 | 55.237 | 1.001× [0.995, 1.004] |
| 528,915 | Look up names | 2185.337 | 2173.407 | 66.033 | 67.856 | 67.065 | 1.001× [0.993, 1.006] |
| 528,915 | Gather rows | 656.079 | 647.787 | 649.428 | 105.465 | 99.754 | 0.999× [0.986, 1.015] |
| 528,915 | Select by name | 2841.449 | 2819.533 | 718.103 | 171.604 | 163.340 | 1.000× [0.997, 1.004] |
| 528,915 | FITS to FITS | 2947.401 | 2926.450 | 830.708 | 287.023 | 276.032 | 1.000× [0.997, 1.004] |

| Rows | Task | Stock / Rastropy | Lookup / Rastropy | Manual / Rastropy | Decisions |
|---:|---|---|---|---|---|
| 10,000 | Look up names | 128.906× [126.891, 129.553] | 1.004× [0.998, 1.010] | 1.002× [0.995, 1.007] | Faster / Inconclusive / Inconclusive |
| 10,000 | Gather rows | 8.758× [8.589, 8.887] | 8.170× [8.050, 8.300] | 1.071× [1.045, 1.085] | Faster / Faster / Faster |
| 10,000 | Select by name | 77.891× [77.084, 79.408] | 3.912× [3.896, 3.971] | 1.031× [1.022, 1.037] | Faster / Faster / Inconclusive |
| 10,000 | FITS to FITS | 20.823× [20.459, 21.446] | 1.763× [1.754, 1.793] | 1.005× [0.992, 1.010] | Faster / Faster / Inconclusive |
| 105,783 | Look up names | 88.531× [86.112, 89.495] | 0.998× [0.994, 1.002] | 1.000× [0.996, 1.004] | Faster / Inconclusive / Inconclusive |
| 105,783 | Gather rows | 10.687× [9.817, 11.556] | 10.931× [9.782, 11.677] | 1.158× [1.116, 1.211] | Faster / Faster / Faster |
| 105,783 | Select by name | 62.726× [60.338, 63.614] | 4.076× [3.889, 4.185] | 1.049× [1.030, 1.064] | Faster / Faster / Inconclusive |
| 105,783 | FITS to FITS | 39.009× [38.442, 39.591] | 2.879× [2.778, 2.916] | 1.038× [1.019, 1.044] | Faster / Faster / Inconclusive |
| 528,915 | Look up names | 29.658× [28.190, 31.672] | 1.015× [0.984, 1.062] | 1.011× [0.987, 1.068] | Faster / Inconclusive / Inconclusive |
| 528,915 | Gather rows | 6.742× [6.332, 7.072] | 6.475× [6.275, 6.649] | 1.090× [1.071, 1.102] | Faster / Faster / Faster |
| 528,915 | Select by name | 15.666× [15.498, 16.501] | 4.209× [4.109, 4.413] | 1.060× [1.040, 1.081] | Faster / Faster / Faster |
| 528,915 | FITS to FITS | 9.987× [9.715, 10.247] | 2.955× [2.861, 3.018] | 1.037× [1.025, 1.054] | Faster / Faster / Inconclusive |

## Process CPU time

| Rows | Task | Stock | Repeat | Lookup | Manual | Rastropy | Stock / repeat |
|---:|---|---:|---:|---:|---:|---:|---|
| 10,000 | Look up names | 194.936 | 207.923 | 1.533 | 1.529 | 1.554 | 1.000× [0.997, 1.004] |
| 10,000 | Gather rows | 10.271 | 9.089 | 8.590 | 1.140 | 1.074 | 1.003× [0.991, 1.014] |
| 10,000 | Select by name | 204.388 | 217.265 | 10.121 | 2.652 | 2.611 | 1.000× [0.998, 1.005] |
| 10,000 | FITS to FITS | 212.666 | 225.898 | 17.904 | 10.141 | 10.410 | 1.000× [0.998, 1.004] |
| 105,783 | Look up names | 2100.493 | 2082.958 | 23.513 | 23.064 | 23.053 | 1.000× [0.996, 1.003] |
| 105,783 | Gather rows | 117.195 | 120.310 | 116.465 | 11.634 | 10.939 | 1.010× [0.989, 1.040] |
| 105,783 | Select by name | 2217.693 | 2216.363 | 141.636 | 36.500 | 34.146 | 1.001× [0.995, 1.004] |
| 105,783 | FITS to FITS | 2238.770 | 2238.223 | 162.352 | 58.402 | 55.236 | 1.001× [0.995, 1.004] |
| 528,915 | Look up names | 2185.167 | 2173.255 | 66.030 | 67.843 | 67.053 | 1.001× [0.993, 1.006] |
| 528,915 | Gather rows | 656.029 | 647.716 | 649.392 | 105.454 | 99.748 | 0.999× [0.985, 1.015] |
| 528,915 | Select by name | 2841.119 | 2819.296 | 718.059 | 171.574 | 163.330 | 1.000× [0.997, 1.004] |
| 528,915 | FITS to FITS | 2947.065 | 2926.203 | 830.650 | 286.986 | 276.016 | 1.000× [0.997, 1.005] |

| Rows | Task | Stock / Rastropy | Lookup / Rastropy | Manual / Rastropy | Decisions |
|---:|---|---|---|---|---|
| 10,000 | Look up names | 128.948× [126.949, 129.542] | 1.004× [0.998, 1.010] | 1.002× [0.994, 1.007] | Faster / Inconclusive / Inconclusive |
| 10,000 | Gather rows | 8.758× [8.589, 8.885] | 8.170× [8.049, 8.300] | 1.071× [1.045, 1.085] | Faster / Faster / Faster |
| 10,000 | Select by name | 77.892× [77.090, 79.417] | 3.914× [3.897, 3.969] | 1.031× [1.022, 1.036] | Faster / Faster / Inconclusive |
| 10,000 | FITS to FITS | 20.823× [20.459, 21.445] | 1.763× [1.754, 1.795] | 1.005× [0.995, 1.010] | Faster / Faster / Inconclusive |
| 105,783 | Look up names | 88.523× [86.106, 89.489] | 0.998× [0.994, 1.002] | 1.000× [0.996, 1.004] | Faster / Inconclusive / Inconclusive |
| 105,783 | Gather rows | 10.694× [9.817, 11.555] | 10.930× [9.780, 11.678] | 1.158× [1.116, 1.210] | Faster / Faster / Faster |
| 105,783 | Select by name | 62.736× [60.340, 63.608] | 4.077× [3.888, 4.184] | 1.049× [1.030, 1.064] | Faster / Faster / Inconclusive |
| 105,783 | FITS to FITS | 38.972× [38.439, 39.588] | 2.879× [2.778, 2.914] | 1.038× [1.019, 1.044] | Faster / Faster / Inconclusive |
| 528,915 | Look up names | 29.661× [28.188, 31.670] | 1.015× [0.984, 1.062] | 1.011× [0.987, 1.068] | Faster / Inconclusive / Inconclusive |
| 528,915 | Gather rows | 6.741× [6.323, 7.072] | 6.474× [6.276, 6.649] | 1.090× [1.071, 1.102] | Faster / Faster / Faster |
| 528,915 | Select by name | 15.667× [15.491, 16.500] | 4.208× [4.107, 4.409] | 1.060× [1.040, 1.081] | Faster / Faster / Faster |
| 528,915 | FITS to FITS | 9.986× [9.715, 10.247] | 2.956× [2.859, 3.017] | 1.036× [1.022, 1.055] | Faster / Faster / Inconclusive |

## Host measurements

Each entry gives median elapsed milliseconds for stock, repeat, lookup,
manual and Rastropy in that order. Peak RSS is the high-water mark in MiB
across all five configurations in that process, including validation.

| Host | Rows | Gather rows | FITS job | Peak MiB |
|---|---:|---|---|---:|
| [0](host0.json) AMD EPYC 9V74 80-Core Processor | 10,000 | 11.41 / 11.49 / 10.17 / 1.33 / 1.22 | 248.81 / 249.11 / 20.88 / 11.72 / 11.51 | 94.4 |
| [0](host0.json) AMD EPYC 9V74 80-Core Processor | 105,783 | 157.52 / 156.08 / 156.45 / 15.86 / 13.17 | 2620.82 / 2624.18 / 206.71 / 66.76 / 64.43 | 137.9 |
| [0](host0.json) AMD EPYC 9V74 80-Core Processor | 528,915 | 764.89 / 767.22 / 753.83 / 112.92 / 103.32 | 3472.91 / 3450.42 / 989.84 / 341.62 / 327.10 | 339.7 |
| [1](host1.json) AMD EPYC 9V74 80-Core Processor | 10,000 | 10.44 / 10.39 / 9.97 / 1.26 / 1.17 | 250.97 / 250.15 / 19.85 / 11.04 / 11.04 | 94.5 |
| [1](host1.json) AMD EPYC 9V74 80-Core Processor | 105,783 | 124.33 / 122.06 / 119.07 / 11.81 / 9.38 | 2615.66 / 2607.21 / 167.77 / 60.45 / 57.77 | 138.8 |
| [1](host1.json) AMD EPYC 9V74 80-Core Processor | 528,915 | 704.17 / 710.50 / 707.27 / 104.55 / 95.16 | 3353.19 / 3368.83 / 885.57 / 289.17 / 278.75 | 339.6 |
| [2](host2.json) AMD EPYC 9V45 96-Core Processor | 10,000 | 7.49 / 7.51 / 6.99 / 0.96 / 0.92 | 175.11 / 175.33 / 15.62 / 9.22 / 9.24 | 94.6 |
| [2](host2.json) AMD EPYC 9V45 96-Core Processor | 105,783 | 97.79 / 101.27 / 99.70 / 11.03 / 10.07 | 1818.21 / 1802.44 / 138.88 / 49.73 / 48.95 | 137.6 |
| [2](host2.json) AMD EPYC 9V45 96-Core Processor | 528,915 | 604.21 / 600.87 / 597.50 / 110.06 / 102.75 | 2509.64 / 2494.52 / 762.63 / 282.67 / 271.60 | 339.6 |
| [3](host3.json) AMD EPYC 9V45 96-Core Processor | 10,000 | 6.92 / 6.96 / 6.65 / 0.88 / 0.83 | 165.57 / 165.60 / 13.92 / 8.12 / 8.05 | 94.6 |
| [3](host3.json) AMD EPYC 9V45 96-Core Processor | 105,783 | 81.63 / 80.59 / 79.89 / 10.59 / 10.74 | 1756.57 / 1750.93 / 117.49 / 49.06 / 48.44 | 137.9 |
| [3](host3.json) AMD EPYC 9V45 96-Core Processor | 528,915 | 556.68 / 561.59 / 560.56 / 97.94 / 93.12 | 2359.91 / 2371.25 / 708.38 / 257.78 / 248.21 | 339.5 |
