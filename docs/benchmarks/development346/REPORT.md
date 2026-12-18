# Writing FITS tables and selecting SDSS photometry

[Measured revision](https://github.com/BowangLan/rastropy/tree/6240b1a9caae18451578aa95e2e6ccba8d4ca2fe) ·
[Four hosts](https://github.com/BowangLan/rastropy/actions/runs/50364500261) ·
[Protocol](METHOD.md) · [Correctness and limitations](PROOF.md)

Each catalog case has 32 rounds. The 4,231,320-row stress case repeats
five-band measurements eight times. It only measures output, with 24
rounds. Stock and Repeat are Astropy. Previous uses Rust for lookup and
gathering. Rastropy adds Rust output packing. Both use the same binary.
The write-only stress test omits Previous because the search is absent.

Times are medians in milliseconds. Speedups are medians of paired
ratios. The intervals resample whole rounds within fixed hosts. Selection
contains lookup and gathering. The full FITS time includes reading, indexing,
selection and output. The controls compare two Astropy visits. A control
interval outside 0.95–1.05 withholds both speedups for that row.

## Elapsed time

| Rows | Task | Stock | Repeat | Previous | Rastropy | Stock / Repeat |
|---:|---|---:|---:|---:|---:|---|
| 10,000 | Read FITS | 2.882 | 2.841 | 2.827 | 2.846 | 1.012× [0.990, 1.031] |
| 10,000 | Build index | 0.252 | 0.250 | 0.247 | 0.253 | 1.001× [0.979, 1.015] |
| 10,000 | Look up names | 158.600 | 158.950 | 0.560 | 0.569 | 0.998× [0.988, 1.005] |
| 10,000 | Gather rows | 7.420 | 7.486 | 0.885 | 0.886 | 0.992× [0.986, 1.006] |
| 10,000 | Select by name | 166.255 | 166.510 | 1.456 | 1.454 | 0.999× [0.989, 1.006] |
| 10,000 | Write FITS | 4.164 | 4.215 | 3.725 | 2.707 | 1.002× [0.992, 1.008] |
| 10,000 | FITS to FITS | 173.626 | 173.747 | 8.275 | 7.279 | 1.000× [0.988, 1.005] |
| 105,783 | Read FITS | 4.171 | 4.180 | 4.192 | 4.154 | 1.006× [0.990, 1.031] |
| 105,783 | Build index | 1.498 | 1.493 | 1.496 | 1.489 | 0.998× [0.981, 1.012] |
| 105,783 | Look up names | 1683.421 | 1692.048 | 5.383 | 5.409 | 1.000× [0.993, 1.006] |
| 105,783 | Gather rows | 90.338 | 89.986 | 9.030 | 9.241 | 0.986× [0.942, 1.007] |
| 105,783 | Select by name | 1782.294 | 1778.668 | 14.775 | 14.764 | 0.999× [0.993, 1.004] |
| 105,783 | Write FITS | 13.145 | 12.979 | 12.965 | 7.328 | 1.003× [0.996, 1.011] |
| 105,783 | FITS to FITS | 1801.210 | 1797.886 | 33.339 | 27.640 | 0.999× [0.993, 1.003] |
| 528,915 | Read FITS | 13.334 | 13.347 | 13.301 | 13.376 | 1.003× [0.993, 1.011] |
| 528,915 | Build index | 7.100 | 7.148 | 7.153 | 7.136 | 0.999× [0.990, 1.009] |
| 528,915 | Look up names | 1786.923 | 1774.883 | 18.643 | 18.595 | 1.000× [0.992, 1.008] |
| 528,915 | Gather rows | 573.782 | 564.678 | 99.487 | 99.774 | 1.005× [0.994, 1.020] |
| 528,915 | Select by name | 2360.196 | 2350.607 | 117.169 | 117.940 | 1.002× [0.994, 1.008] |
| 528,915 | Write FITS | 78.808 | 77.639 | 80.618 | 46.221 | 0.995× [0.986, 1.009] |
| 528,915 | FITS to FITS | 2460.224 | 2447.357 | 217.956 | 184.223 | 1.003× [0.995, 1.007] |
| 4,231,320 | Write FITS | 664.034 | 683.239 | — | 318.054 | 1.000× [0.994, 1.008] |

| Rows | Task | Astropy / Rastropy | Previous / Rastropy | Decisions |
|---:|---|---|---|---|
| 10,000 | Read FITS | 0.994× [0.984, 1.014] | 0.986× [0.978, 1.002] | Inconclusive / Inconclusive |
| 10,000 | Build index | 1.007× [0.997, 1.031] | 0.994× [0.975, 1.007] | Inconclusive / Inconclusive |
| 10,000 | Look up names | 286.920× [281.110, 294.516] | 0.991× [0.975, 1.007] | Faster / Inconclusive |
| 10,000 | Gather rows | 8.471× [8.348, 8.659] | 0.982× [0.970, 1.000] | Faster / Inconclusive |
| 10,000 | Select by name | 116.070× [115.509, 118.680] | 0.984× [0.975, 0.995] | Faster / Inconclusive |
| 10,000 | Write FITS | 1.545× [1.528, 1.561] | 1.390× [1.380, 1.417] | Faster / Faster |
| 10,000 | FITS to FITS | 24.516× [23.940, 24.750] | 1.143× [1.134, 1.162] | Faster / Faster |
| 105,783 | Read FITS | 1.024× [0.992, 1.038] | 1.007× [0.994, 1.018] | Inconclusive / Inconclusive |
| 105,783 | Build index | 1.007× [0.995, 1.020] | 1.004× [0.995, 1.012] | Inconclusive / Inconclusive |
| 105,783 | Look up names | 312.436× [307.501, 318.814] | 1.002× [0.991, 1.006] | Faster / Inconclusive |
| 105,783 | Gather rows | — | — | Unstable / Unstable |
| 105,783 | Select by name | 137.668× [129.362, 146.023] | 0.974× [0.957, 1.022] | Faster / Inconclusive |
| 105,783 | Write FITS | 1.814× [1.796, 1.838] | 1.802× [1.755, 1.821] | Faster / Faster |
| 105,783 | FITS to FITS | 69.230× [67.954, 71.886] | 1.242× [1.202, 1.296] | Faster / Faster |
| 528,915 | Read FITS | 0.994× [0.982, 1.006] | 0.997× [0.978, 1.003] | Inconclusive / Inconclusive |
| 528,915 | Build index | 0.993× [0.986, 1.005] | 1.000× [0.992, 1.012] | Inconclusive / Inconclusive |
| 528,915 | Look up names | 105.190× [97.723, 107.177] | 0.983× [0.960, 1.025] | Faster / Inconclusive |
| 528,915 | Gather rows | 5.879× [5.714, 6.006] | 1.004× [0.991, 1.012] | Faster / Inconclusive |
| 528,915 | Select by name | 20.704× [20.241, 20.898] | 1.004× [0.988, 1.015] | Faster / Inconclusive |
| 528,915 | Write FITS | 1.704× [1.656, 1.774] | 1.741× [1.721, 1.777] | Faster / Faster |
| 528,915 | FITS to FITS | 13.615× [13.241, 13.784] | 1.195× [1.182, 1.202] | Faster / Faster |
| 4,231,320 | Write FITS | 2.102× [2.083, 2.122] | — | Faster |

## Process CPU time

| Rows | Task | Stock | Repeat | Previous | Rastropy | Stock / Repeat |
|---:|---|---:|---:|---:|---:|---|
| 10,000 | Read FITS | 2.881 | 2.839 | 2.825 | 2.845 | 1.012× [0.990, 1.031] |
| 10,000 | Build index | 0.252 | 0.251 | 0.247 | 0.253 | 1.001× [0.979, 1.015] |
| 10,000 | Look up names | 158.531 | 158.952 | 0.560 | 0.570 | 0.998× [0.988, 1.005] |
| 10,000 | Gather rows | 7.412 | 7.463 | 0.884 | 0.886 | 0.993× [0.986, 1.002] |
| 10,000 | Select by name | 166.170 | 166.460 | 1.457 | 1.454 | 0.999× [0.988, 1.006] |
| 10,000 | Write FITS | 4.166 | 4.217 | 3.720 | 2.708 | 1.003× [0.992, 1.009] |
| 10,000 | FITS to FITS | 173.477 | 173.709 | 8.267 | 7.275 | 1.000× [0.989, 1.005] |
| 105,783 | Read FITS | 4.170 | 4.179 | 4.192 | 4.153 | 1.006× [0.990, 1.031] |
| 105,783 | Build index | 1.499 | 1.494 | 1.497 | 1.490 | 0.998× [0.981, 1.012] |
| 105,783 | Look up names | 1683.113 | 1691.951 | 5.384 | 5.411 | 1.000× [0.993, 1.006] |
| 105,783 | Gather rows | 90.307 | 89.978 | 9.032 | 9.233 | 0.986× [0.942, 1.007] |
| 105,783 | Select by name | 1782.116 | 1778.498 | 14.778 | 14.758 | 0.999× [0.993, 1.004] |
| 105,783 | Write FITS | 13.148 | 12.974 | 12.968 | 7.331 | 1.004× [0.995, 1.012] |
| 105,783 | FITS to FITS | 1801.113 | 1797.691 | 33.312 | 27.632 | 0.999× [0.993, 1.003] |
| 528,915 | Read FITS | 13.334 | 13.347 | 13.300 | 13.376 | 1.003× [0.992, 1.011] |
| 528,915 | Build index | 7.103 | 7.151 | 7.156 | 7.138 | 0.999× [0.990, 1.009] |
| 528,915 | Look up names | 1786.616 | 1774.720 | 18.645 | 18.597 | 1.000× [0.992, 1.007] |
| 528,915 | Gather rows | 573.700 | 564.628 | 99.486 | 99.773 | 1.005× [0.993, 1.020] |
| 528,915 | Select by name | 2359.937 | 2350.422 | 116.826 | 117.558 | 1.001× [0.994, 1.008] |
| 528,915 | Write FITS | 78.795 | 77.642 | 80.620 | 46.074 | 0.995× [0.986, 1.009] |
| 528,915 | FITS to FITS | 2458.742 | 2447.175 | 217.913 | 183.845 | 1.003× [0.995, 1.007] |
| 4,231,320 | Write FITS | 663.934 | 682.336 | — | 318.015 | 1.000× [0.994, 1.008] |

| Rows | Task | Astropy / Rastropy | Previous / Rastropy | Decisions |
|---:|---|---|---|---|
| 10,000 | Read FITS | 0.994× [0.984, 1.014] | 0.986× [0.978, 1.002] | Inconclusive / Inconclusive |
| 10,000 | Build index | 1.006× [0.996, 1.025] | 0.994× [0.974, 1.007] | Inconclusive / Inconclusive |
| 10,000 | Look up names | 286.425× [280.570, 294.247] | 0.991× [0.976, 1.007] | Faster / Inconclusive |
| 10,000 | Gather rows | 8.460× [8.346, 8.655] | 0.981× [0.972, 1.000] | Faster / Inconclusive |
| 10,000 | Select by name | 115.934× [115.373, 118.743] | 0.986× [0.975, 0.995] | Faster / Inconclusive |
| 10,000 | Write FITS | 1.545× [1.528, 1.561] | 1.390× [1.380, 1.417] | Faster / Faster |
| 10,000 | FITS to FITS | 24.522× [23.948, 24.754] | 1.143× [1.134, 1.162] | Faster / Faster |
| 105,783 | Read FITS | 1.024× [0.993, 1.038] | 1.007× [0.995, 1.018] | Inconclusive / Inconclusive |
| 105,783 | Build index | 1.007× [0.996, 1.020] | 1.004× [0.995, 1.011] | Inconclusive / Inconclusive |
| 105,783 | Look up names | 312.257× [307.355, 318.715] | 1.002× [0.991, 1.006] | Faster / Inconclusive |
| 105,783 | Gather rows | — | — | Unstable / Unstable |
| 105,783 | Select by name | 137.637× [129.167, 145.846] | 0.974× [0.957, 1.022] | Faster / Inconclusive |
| 105,783 | Write FITS | 1.814× [1.796, 1.838] | 1.802× [1.755, 1.818] | Faster / Faster |
| 105,783 | FITS to FITS | 69.263× [67.910, 71.887] | 1.241× [1.202, 1.296] | Faster / Faster |
| 528,915 | Read FITS | 0.993× [0.982, 1.006] | 0.997× [0.978, 1.003] | Inconclusive / Inconclusive |
| 528,915 | Build index | 0.993× [0.986, 1.005] | 1.000× [0.992, 1.011] | Inconclusive / Inconclusive |
| 528,915 | Look up names | 105.220× [97.741, 107.025] | 0.984× [0.960, 1.025] | Faster / Inconclusive |
| 528,915 | Gather rows | 5.879× [5.711, 6.006] | 1.003× [0.986, 1.009] | Faster / Inconclusive |
| 528,915 | Select by name | 20.702× [20.239, 20.877] | 1.002× [0.985, 1.015] | Faster / Inconclusive |
| 528,915 | Write FITS | 1.703× [1.657, 1.774] | 1.741× [1.720, 1.777] | Faster / Faster |
| 528,915 | FITS to FITS | 13.615× [13.251, 13.778] | 1.198× [1.177, 1.207] | Faster / Faster |
| 4,231,320 | Write FITS | 2.107× [2.095, 2.124] | — | Faster |

## Individual hosts

Median elapsed milliseconds in the order Stock, Repeat, Previous
(when applicable), Rastropy. Peak RSS in MiB includes every method
and validation in that process. Stress follows the five-band job.

| Host | Rows | Write FITS | FITS to FITS | Peak MiB |
|---|---:|---|---|---:|
| [0](host0.json) AMD EPYC 9V45 96-Core Processor | 10,000 | 4.068 / 3.904 / 3.678 / 2.583 | 172.273 / 172.846 / 7.944 / 6.814 | 93.8 |
| [0](host0.json) AMD EPYC 9V45 96-Core Processor | 105,783 | 13.145 / 12.975 / 13.024 / 7.383 | 1814.907 / 1806.964 / 30.903 / 26.025 | 137.7 |
| [0](host0.json) AMD EPYC 9V45 96-Core Processor | 528,915 | 76.048 / 75.906 / 78.482 / 45.846 | 2445.534 / 2447.357 / 214.370 / 181.602 | 338.5 |
| [0](host0.json) AMD EPYC 9V45 96-Core Processor | 4,231,320 | 656.231 / 655.104 / 318.054 | — | 1123.0 |
| [1](host1.json) AMD EPYC 7763 64-Core Processor | 10,000 | 6.980 / 6.982 / 6.746 / 4.561 | 421.223 / 422.192 / 13.912 / 11.894 | 92.6 |
| [1](host1.json) AMD EPYC 7763 64-Core Processor | 105,783 | 23.355 / 23.299 / 22.803 / 10.580 | 4192.992 / 4203.598 / 51.354 / 39.475 | 136.0 |
| [1](host1.json) AMD EPYC 7763 64-Core Processor | 528,915 | 120.987 / 122.271 / 125.735 / 63.176 | 5072.865 / 5053.446 / 290.522 / 230.308 | 337.9 |
| [1](host1.json) AMD EPYC 7763 64-Core Processor | 4,231,320 | 1007.359 / 1007.117 / 449.162 | — | 1122.5 |
| [2](host2.json) AMD EPYC 9V45 96-Core Processor | 10,000 | 4.177 / 4.215 / 3.707 / 2.683 | 173.393 / 174.132 / 8.185 / 7.204 | 93.8 |
| [2](host2.json) AMD EPYC 9V45 96-Core Processor | 105,783 | 12.859 / 12.894 / 12.636 / 7.150 | 1746.518 / 1758.215 / 32.844 / 26.428 | 137.7 |
| [2](host2.json) AMD EPYC 9V45 96-Core Processor | 528,915 | 74.687 / 75.208 / 77.455 / 45.160 | 2347.933 / 2362.803 / 206.210 / 173.745 | 338.8 |
| [2](host2.json) AMD EPYC 9V45 96-Core Processor | 4,231,320 | 646.644 / 675.059 / 310.750 | — | 1123.5 |
| [3](host3.json) AMD EPYC 9V45 96-Core Processor | 10,000 | 4.075 / 4.130 / 3.659 / 2.712 | 170.590 / 172.116 / 8.168 / 7.388 | 93.8 |
| [3](host3.json) AMD EPYC 9V45 96-Core Processor | 105,783 | 13.123 / 12.766 / 12.589 / 7.267 | 1744.817 / 1754.052 / 32.269 / 28.021 | 138.1 |
| [3](host3.json) AMD EPYC 9V45 96-Core Processor | 528,915 | 79.392 / 78.306 / 81.660 / 46.505 | 2448.229 / 2436.523 / 220.921 / 186.300 | 338.9 |
| [3](host3.json) AMD EPYC 9V45 96-Core Processor | 4,231,320 | 677.434 / 679.909 / 316.235 | — | 1123.6 |
