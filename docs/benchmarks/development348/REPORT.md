# Selecting SDSS photometry using Table.loc

[Measured revision](https://github.com/BowangLan/rastropy/tree/06a41f6214f255591b4ea085e6887c5f6ea9a969) ·
[Four hosts](https://github.com/BowangLan/rastropy/actions/runs/50371186851) ·
[Protocol](METHOD.md) · [Correctness and limitations](PROOF.md)

Each size and key has 32 measured rounds. Stock and Repeat are Astropy.
List and Direct use the same Rust lookup, index updates, packed gather
and FITS writer. List creates a Python list of row numbers and converts
it back into a native vector. Direct reuses the Rust result. IDs are
source row numbers. Both queries return the same records in the same order.

Times are medians in milliseconds. Speedups are medians of paired ratios
with 95% intervals resampling whole rounds within fixed hosts. Table.loc
includes lookup and gathering. FITS to FITS adds input, index creation
and output. A repeat interval outside 0.95–1.05 withholds both speedups.

## Elapsed time

| Rows and key | Task | Stock | Repeat | List | Direct | Stock / Repeat |
|---:|---|---:|---:|---:|---:|---|
| 10,000 name | Read FITS | 3.095 | 3.092 | 3.109 | 3.111 | 1.002× [0.993, 1.010] |
| 10,000 name | Build index | 0.314 | 0.308 | 0.315 | 0.317 | 0.997× [0.993, 1.013] |
| 10,000 name | Table.loc | 230.753 | 230.420 | 1.690 | 1.363 | 0.999× [0.996, 1.004] |
| 10,000 name | Write FITS | 5.080 | 5.100 | 3.084 | 3.096 | 0.998× [0.994, 1.003] |
| 10,000 name | FITS to FITS | 239.070 | 238.587 | 8.192 | 7.888 | 1.000× [0.996, 1.003] |
| 105,783 name | Read FITS | 5.872 | 5.817 | 5.852 | 5.911 | 0.995× [0.987, 1.005] |
| 105,783 name | Build index | 2.227 | 2.242 | 2.245 | 2.252 | 0.999× [0.990, 1.003] |
| 105,783 name | Table.loc | 2484.360 | 2479.479 | 13.290 | 9.805 | 1.002× [0.999, 1.007] |
| 105,783 name | Write FITS | 22.474 | 22.509 | 8.478 | 8.408 | 0.998× [0.994, 1.005] |
| 105,783 name | FITS to FITS | 2511.615 | 2506.820 | 29.770 | 26.414 | 1.002× [0.999, 1.007] |
| 528,915 name | Read FITS | 17.295 | 18.078 | 17.112 | 17.165 | 0.999× [0.984, 1.011] |
| 528,915 name | Build index | 10.100 | 10.078 | 9.892 | 9.881 | 1.002× [0.997, 1.010] |
| 528,915 name | Table.loc | 3037.989 | 3045.230 | 65.153 | 38.281 | 1.001× [0.997, 1.003] |
| 528,915 name | Write FITS | 106.284 | 110.877 | 52.425 | 53.347 | 0.999× [0.994, 1.001] |
| 528,915 name | FITS to FITS | 3163.116 | 3172.066 | 143.599 | 120.770 | 1.001× [0.997, 1.003] |
| 10,000 ID | Read FITS | 3.122 | 3.124 | 3.121 | 3.137 | 0.998× [0.995, 1.009] |
| 10,000 ID | Build index | 0.198 | 0.198 | 0.203 | 0.201 | 1.007× [0.993, 1.023] |
| 10,000 ID | Table.loc | 186.005 | 186.929 | 2.014 | 1.719 | 0.998× [0.996, 1.001] |
| 10,000 ID | Write FITS | 5.130 | 5.086 | 3.108 | 3.129 | 1.000× [0.996, 1.004] |
| 10,000 ID | FITS to FITS | 194.449 | 195.300 | 8.462 | 8.223 | 0.998× [0.996, 1.001] |
| 105,783 ID | Read FITS | 5.831 | 5.841 | 5.912 | 5.886 | 0.996× [0.985, 1.003] |
| 105,783 ID | Build index | 0.995 | 0.998 | 1.052 | 1.012 | 0.989× [0.982, 1.006] |
| 105,783 ID | Table.loc | 7619.601 | 7624.861 | 16.498 | 12.648 | 1.000× [0.999, 1.001] |
| 105,783 ID | Write FITS | 22.779 | 22.523 | 8.495 | 8.456 | 1.003× [0.999, 1.007] |
| 105,783 ID | FITS to FITS | 7651.608 | 7656.786 | 32.187 | 28.324 | 1.000× [0.999, 1.001] |
| 528,915 ID | Read FITS | 16.717 | 17.113 | 16.786 | 17.240 | 0.995× [0.980, 1.005] |
| 528,915 ID | Build index | 4.866 | 4.857 | 4.829 | 4.767 | 1.004× [0.994, 1.021] |
| 528,915 ID | Table.loc | 48236.998 | 48259.476 | 77.672 | 53.067 | 1.000× [0.999, 1.001] |
| 528,915 ID | Write FITS | 114.282 | 114.737 | 52.704 | 55.922 | 0.998× [0.992, 1.006] |
| 528,915 ID | FITS to FITS | 48375.204 | 48394.698 | 150.697 | 132.275 | 1.000× [0.999, 1.001] |

| Rows and key | Task | Astropy / Direct | List / Direct | Decisions |
|---:|---|---|---|---|
| 10,000 name | Read FITS | 0.993× [0.988, 1.007] | 0.996× [0.991, 1.004] | Inconclusive / Inconclusive |
| 10,000 name | Build index | 0.984× [0.964, 1.002] | 0.985× [0.971, 0.993] | Inconclusive / Inconclusive |
| 10,000 name | Table.loc | 171.591× [168.589, 173.007] | 1.227× [1.211, 1.252] | Faster / Faster |
| 10,000 name | Write FITS | 1.607× [1.582, 1.615] | 1.000× [0.996, 1.003] | Faster / Inconclusive |
| 10,000 name | FITS to FITS | 30.043× [29.909, 30.156] | 1.037× [1.032, 1.039] | Faster / Inconclusive |
| 105,783 name | Read FITS | 0.996× [0.987, 1.003] | 0.997× [0.986, 1.007] | Inconclusive / Inconclusive |
| 105,783 name | Build index | 0.998× [0.993, 1.008] | 0.998× [0.992, 1.007] | Inconclusive / Inconclusive |
| 105,783 name | Table.loc | 255.649× [247.098, 263.122] | 1.444× [1.386, 1.482] | Faster / Faster |
| 105,783 name | Write FITS | 2.391× [2.356, 2.515] | 1.006× [0.993, 1.014] | Faster / Inconclusive |
| 105,783 name | FITS to FITS | 96.535× [92.619, 102.527] | 1.186× [1.146, 1.202] | Faster / Faster |
| 528,915 name | Read FITS | 1.002× [0.998, 1.007] | 0.996× [0.989, 1.010] | Inconclusive / Inconclusive |
| 528,915 name | Build index | 1.010× [1.001, 1.018] | 1.001× [0.998, 1.005] | Inconclusive / Inconclusive |
| 528,915 name | Table.loc | 81.615× [81.468, 82.048] | 1.686× [1.663, 1.728] | Faster / Faster |
| 528,915 name | Write FITS | 1.963× [1.946, 1.970] | 0.979× [0.967, 0.983] | Faster / Inconclusive |
| 528,915 name | FITS to FITS | 28.376× [28.040, 28.463] | 1.229× [1.215, 1.233] | Faster / Faster |
| 10,000 ID | Read FITS | 0.996× [0.990, 1.002] | 0.996× [0.992, 1.006] | Inconclusive / Inconclusive |
| 10,000 ID | Build index | 0.998× [0.984, 1.005] | 0.997× [0.987, 1.019] | Inconclusive / Inconclusive |
| 10,000 ID | Table.loc | 108.711× [107.952, 109.084] | 1.185× [1.170, 1.194] | Faster / Faster |
| 10,000 ID | Write FITS | 1.587× [1.566, 1.602] | 1.000× [0.995, 1.005] | Faster / Inconclusive |
| 10,000 ID | FITS to FITS | 23.630× [23.599, 23.788] | 1.040× [1.032, 1.044] | Faster / Inconclusive |
| 105,783 ID | Read FITS | 0.997× [0.987, 1.001] | 0.999× [0.991, 1.005] | Inconclusive / Inconclusive |
| 105,783 ID | Build index | 1.001× [0.988, 1.009] | 1.000× [0.995, 1.016] | Inconclusive / Inconclusive |
| 105,783 ID | Table.loc | 544.072× [542.350, 550.561] | 1.333× [1.298, 1.361] | Faster / Faster |
| 105,783 ID | Write FITS | 2.576× [2.545, 2.606] | 1.013× [1.009, 1.018] | Faster / Inconclusive |
| 105,783 ID | FITS to FITS | 260.405× [257.230, 261.301] | 1.172× [1.141, 1.187] | Faster / Faster |
| 528,915 ID | Read FITS | 0.985× [0.965, 0.999] | 0.998× [0.965, 1.012] | Inconclusive / Inconclusive |
| 528,915 ID | Build index | 1.012× [0.994, 1.019] | 1.010× [0.990, 1.024] | Inconclusive / Inconclusive |
| 528,915 ID | Table.loc | 737.841× [734.904, 870.518] | 1.469× [1.460, 1.522] | Faster / Faster |
| 528,915 ID | Write FITS | 1.845× [1.799, 1.981] | 0.921× [0.904, 0.938] | Faster / Slower |
| 528,915 ID | FITS to FITS | 259.794× [258.270, 351.092] | 1.174× [1.142, 1.190] | Faster / Faster |

## Process CPU time

| Rows and key | Task | Stock | Repeat | List | Direct | Stock / Repeat |
|---:|---|---:|---:|---:|---:|---|
| 10,000 name | Read FITS | 3.092 | 3.091 | 3.107 | 3.110 | 1.002× [0.993, 1.010] |
| 10,000 name | Build index | 0.315 | 0.309 | 0.316 | 0.317 | 0.997× [0.993, 1.013] |
| 10,000 name | Table.loc | 230.724 | 230.391 | 1.691 | 1.364 | 0.999× [0.996, 1.004] |
| 10,000 name | Write FITS | 5.081 | 5.101 | 3.084 | 3.096 | 0.998× [0.994, 1.003] |
| 10,000 name | FITS to FITS | 239.038 | 238.553 | 8.190 | 7.886 | 1.000× [0.996, 1.003] |
| 105,783 name | Read FITS | 5.872 | 5.817 | 5.852 | 5.911 | 0.995× [0.987, 1.006] |
| 105,783 name | Build index | 2.228 | 2.243 | 2.246 | 2.252 | 0.999× [0.990, 1.003] |
| 105,783 name | Table.loc | 2484.189 | 2479.306 | 13.291 | 9.807 | 1.003× [0.999, 1.007] |
| 105,783 name | Write FITS | 22.477 | 22.510 | 8.479 | 8.406 | 0.999× [0.994, 1.005] |
| 105,783 name | FITS to FITS | 2511.437 | 2506.633 | 29.768 | 26.409 | 1.003× [0.999, 1.007] |
| 528,915 name | Read FITS | 17.289 | 18.078 | 17.107 | 17.164 | 0.999× [0.984, 1.011] |
| 528,915 name | Build index | 10.102 | 10.080 | 9.894 | 9.882 | 1.003× [0.997, 1.010] |
| 528,915 name | Table.loc | 3037.497 | 3045.025 | 65.149 | 38.269 | 1.000× [0.997, 1.002] |
| 528,915 name | Write FITS | 104.693 | 110.878 | 52.289 | 53.342 | 0.999× [0.993, 1.001] |
| 528,915 name | FITS to FITS | 3162.609 | 3171.848 | 143.595 | 120.761 | 1.000× [0.997, 1.002] |
| 10,000 ID | Read FITS | 3.121 | 3.123 | 3.120 | 3.136 | 0.999× [0.995, 1.009] |
| 10,000 ID | Build index | 0.199 | 0.199 | 0.203 | 0.202 | 1.007× [0.991, 1.023] |
| 10,000 ID | Table.loc | 185.998 | 186.909 | 2.015 | 1.720 | 0.998× [0.996, 1.001] |
| 10,000 ID | Write FITS | 5.131 | 5.087 | 3.109 | 3.130 | 1.000× [0.996, 1.004] |
| 10,000 ID | FITS to FITS | 194.434 | 195.281 | 8.460 | 8.218 | 0.998× [0.996, 1.001] |
| 105,783 ID | Read FITS | 5.827 | 5.841 | 5.912 | 5.885 | 0.996× [0.984, 1.003] |
| 105,783 ID | Build index | 0.996 | 0.998 | 1.053 | 1.013 | 0.989× [0.983, 1.006] |
| 105,783 ID | Table.loc | 7619.096 | 7624.490 | 16.499 | 12.649 | 1.000× [0.999, 1.001] |
| 105,783 ID | Write FITS | 22.781 | 22.525 | 8.498 | 8.458 | 1.004× [0.998, 1.007] |
| 105,783 ID | FITS to FITS | 7651.090 | 7656.410 | 32.181 | 28.323 | 1.000× [0.999, 1.001] |
| 528,915 ID | Read FITS | 16.717 | 17.113 | 16.785 | 17.239 | 0.993× [0.980, 1.005] |
| 528,915 ID | Build index | 4.868 | 4.858 | 4.831 | 4.769 | 1.004× [0.994, 1.021] |
| 528,915 ID | Table.loc | 48177.396 | 48195.729 | 77.669 | 53.016 | 1.000× [0.999, 1.001] |
| 528,915 ID | Write FITS | 114.272 | 114.738 | 52.706 | 55.925 | 0.998× [0.992, 1.006] |
| 528,915 ID | FITS to FITS | 48315.567 | 48329.347 | 150.585 | 132.267 | 1.000× [0.999, 1.001] |

| Rows and key | Task | Astropy / Direct | List / Direct | Decisions |
|---:|---|---|---|---|
| 10,000 name | Read FITS | 0.993× [0.988, 1.007] | 0.997× [0.992, 1.004] | Inconclusive / Inconclusive |
| 10,000 name | Build index | 0.983× [0.963, 1.001] | 0.985× [0.971, 0.993] | Inconclusive / Inconclusive |
| 10,000 name | Table.loc | 171.449× [168.425, 172.851] | 1.227× [1.210, 1.253] | Faster / Faster |
| 10,000 name | Write FITS | 1.607× [1.582, 1.615] | 1.000× [0.996, 1.003] | Faster / Inconclusive |
| 10,000 name | FITS to FITS | 30.045× [29.910, 30.159] | 1.037× [1.032, 1.039] | Faster / Inconclusive |
| 105,783 name | Read FITS | 0.997× [0.987, 1.003] | 0.997× [0.986, 1.007] | Inconclusive / Inconclusive |
| 105,783 name | Build index | 0.998× [0.994, 1.008] | 0.998× [0.992, 1.008] | Inconclusive / Inconclusive |
| 105,783 name | Table.loc | 255.565× [247.189, 263.067] | 1.444× [1.386, 1.482] | Faster / Faster |
| 105,783 name | Write FITS | 2.392× [2.356, 2.516] | 1.006× [0.994, 1.014] | Faster / Inconclusive |
| 105,783 name | FITS to FITS | 96.555× [92.833, 102.546] | 1.186× [1.146, 1.202] | Faster / Faster |
| 528,915 name | Read FITS | 1.002× [0.998, 1.007] | 0.996× [0.989, 1.010] | Inconclusive / Inconclusive |
| 528,915 name | Build index | 1.010× [1.001, 1.018] | 1.001× [0.998, 1.005] | Inconclusive / Inconclusive |
| 528,915 name | Table.loc | 81.597× [81.451, 82.028] | 1.686× [1.663, 1.729] | Faster / Faster |
| 528,915 name | Write FITS | 1.967× [1.946, 1.973] | 0.979× [0.966, 0.983] | Faster / Inconclusive |
| 528,915 name | FITS to FITS | 28.377× [28.038, 28.455] | 1.229× [1.215, 1.233] | Faster / Faster |
| 10,000 ID | Read FITS | 0.996× [0.990, 1.002] | 0.996× [0.991, 1.006] | Inconclusive / Inconclusive |
| 10,000 ID | Build index | 0.998× [0.983, 1.006] | 0.998× [0.987, 1.018] | Inconclusive / Inconclusive |
| 10,000 ID | Table.loc | 108.643× [107.921, 108.952] | 1.184× [1.170, 1.193] | Faster / Faster |
| 10,000 ID | Write FITS | 1.592× [1.582, 1.602] | 1.000× [0.996, 1.005] | Faster / Inconclusive |
| 10,000 ID | FITS to FITS | 23.639× [23.606, 23.791] | 1.040× [1.032, 1.045] | Faster / Inconclusive |
| 105,783 ID | Read FITS | 0.997× [0.987, 1.001] | 0.999× [0.991, 1.006] | Inconclusive / Inconclusive |
| 105,783 ID | Build index | 1.000× [0.988, 1.008] | 1.000× [0.994, 1.016] | Inconclusive / Inconclusive |
| 105,783 ID | Table.loc | 543.981× [542.267, 550.460] | 1.333× [1.298, 1.361] | Faster / Faster |
| 105,783 ID | Write FITS | 2.576× [2.544, 2.606] | 1.013× [1.010, 1.018] | Faster / Inconclusive |
| 105,783 ID | FITS to FITS | 260.410× [257.327, 261.194] | 1.172× [1.141, 1.187] | Faster / Faster |
| 528,915 ID | Read FITS | 0.987× [0.964, 1.000] | 0.998× [0.965, 1.011] | Inconclusive / Inconclusive |
| 528,915 ID | Build index | 1.012× [0.994, 1.019] | 1.010× [0.990, 1.024] | Inconclusive / Inconclusive |
| 528,915 ID | Table.loc | 737.953× [733.859, 872.786] | 1.469× [1.460, 1.522] | Faster / Faster |
| 528,915 ID | Write FITS | 1.844× [1.799, 1.981] | 0.921× [0.904, 0.938] | Faster / Slower |
| 528,915 ID | FITS to FITS | 259.643× [257.963, 350.842] | 1.174× [1.142, 1.190] | Faster / Faster |

## Individual hosts

Median elapsed milliseconds in the order Stock, Repeat, List and
Direct. Peak RSS in MiB includes every method
and validation in that process.

| Host | Rows and key | Table.loc | FITS to FITS | Peak MiB |
|---|---:|---|---|---:|
| [0](host0.json) Intel(R) Xeon(R) 6975P-C | 10,000 name | 220.458 / 220.105 / 1.577 / 1.308 | 228.265 / 227.996 / 7.866 / 7.583 | 93.9 |
| [0](host0.json) Intel(R) Xeon(R) 6975P-C | 105,783 name | 2381.606 / 2378.356 / 12.945 / 9.706 | 2414.115 / 2411.000 / 29.260 / 26.123 | 137.1 |
| [0](host0.json) Intel(R) Xeon(R) 6975P-C | 528,915 name | 2864.180 / 2851.998 / 59.303 / 36.111 | 3007.432 / 2994.766 / 138.489 / 116.865 | 333.9 |
| [0](host0.json) Intel(R) Xeon(R) 6975P-C | 10,000 ID | 179.801 / 179.484 / 1.948 / 1.680 | 187.497 / 187.228 / 8.195 / 7.887 | 93.7 |
| [0](host0.json) Intel(R) Xeon(R) 6975P-C | 105,783 ID | 7649.859 / 7657.526 / 15.825 / 12.459 | 7681.776 / 7690.657 / 31.042 / 27.531 | 135.5 |
| [0](host0.json) Intel(R) Xeon(R) 6975P-C | 528,915 ID | 65043.798 / 65093.135 / 74.757 / 53.475 | 65193.514 / 65236.313 / 151.795 / 133.406 | 326.5 |
| [1](host1.json) Intel(R) Xeon(R) 6975P-C | 10,000 name | 219.208 / 218.186 / 1.717 / 1.442 | 228.028 / 226.843 / 8.295 / 8.119 | 94.0 |
| [1](host1.json) Intel(R) Xeon(R) 6975P-C | 105,783 name | 2361.752 / 2352.810 / 14.693 / 10.371 | 2395.219 / 2386.508 / 32.309 / 27.830 | 137.2 |
| [1](host1.json) Intel(R) Xeon(R) 6975P-C | 528,915 name | 2848.214 / 2852.299 / 62.888 / 39.310 | 2992.964 / 2997.310 / 146.371 / 123.988 | 335.0 |
| [1](host1.json) Intel(R) Xeon(R) 6975P-C | 10,000 ID | 185.641 / 186.562 / 2.056 / 1.796 | 194.216 / 195.197 / 8.550 / 8.272 | 93.8 |
| [1](host1.json) Intel(R) Xeon(R) 6975P-C | 105,783 ID | 7583.915 / 7591.737 / 16.336 / 13.029 | 7616.760 / 7624.429 / 32.558 / 29.329 | 135.6 |
| [1](host1.json) Intel(R) Xeon(R) 6975P-C | 528,915 ID | 64979.021 / 64965.256 / 73.817 / 52.020 | 65122.168 / 65109.170 / 149.796 / 131.347 | 326.4 |
| [2](host2.json) AMD EPYC 9V74 80-Core Processor | 10,000 name | 310.591 / 310.608 / 2.238 / 1.792 | 321.698 / 322.097 / 11.125 / 10.715 | 92.6 |
| [2](host2.json) AMD EPYC 9V74 80-Core Processor | 105,783 name | 3351.462 / 3328.686 / 18.034 / 12.358 | 3379.571 / 3356.687 / 35.687 / 30.099 | 134.7 |
| [2](host2.json) AMD EPYC 9V74 80-Core Processor | 528,915 name | 4076.708 / 4075.178 / 83.379 / 46.211 | 4204.279 / 4206.090 / 166.315 / 130.296 | 333.5 |
| [2](host2.json) AMD EPYC 9V74 80-Core Processor | 10,000 ID | 240.448 / 239.882 / 2.632 / 2.185 | 251.313 / 250.547 / 11.187 / 10.737 | 92.6 |
| [2](host2.json) AMD EPYC 9V74 80-Core Processor | 105,783 ID | 8058.434 / 8048.020 / 22.435 / 16.026 | 8085.278 / 8074.617 / 38.242 / 31.648 | 134.7 |
| [2](host2.json) AMD EPYC 9V74 80-Core Processor | 528,915 ID | 31569.252 / 31545.594 / 94.931 / 59.693 | 31698.635 / 31675.833 / 171.846 / 142.779 | 325.2 |
| [3](host3.json) AMD EPYC 9V74 80-Core Processor | 10,000 name | 238.257 / 239.678 / 1.675 / 1.319 | 246.621 / 248.077 / 8.181 / 7.810 | 93.8 |
| [3](host3.json) AMD EPYC 9V74 80-Core Processor | 105,783 name | 2562.436 / 2570.304 / 13.106 / 8.415 | 2584.438 / 2592.369 / 27.109 / 22.305 | 136.9 |
| [3](host3.json) AMD EPYC 9V74 80-Core Processor | 528,915 name | 3205.266 / 3211.551 / 66.595 / 38.265 | 3314.271 / 3320.253 / 136.603 / 108.927 | 335.0 |
| [3](host3.json) AMD EPYC 9V74 80-Core Processor | 10,000 ID | 186.215 / 186.949 / 2.008 / 1.679 | 194.648 / 195.300 / 8.439 / 8.155 | 93.8 |
| [3](host3.json) AMD EPYC 9V74 80-Core Processor | 105,783 ID | 6338.148 / 6335.405 / 16.595 / 12.068 | 6359.590 / 6356.668 / 29.275 / 24.636 | 135.5 |
| [3](host3.json) AMD EPYC 9V74 80-Core Processor | 528,915 ID | 24287.880 / 24265.223 / 79.451 / 48.549 | 24397.043 / 24375.569 / 144.286 / 117.532 | 326.3 |
