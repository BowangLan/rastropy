# Building an SDSS name index and retrieving every quasar

[Source](https://github.com/BowangLan/rastropy/tree/ae8c2b0e8cb72ab9b0418dab28b601baccf8a747) ·
[Four jobs](https://github.com/BowangLan/rastropy/actions/runs/50382950369) ·
[Protocol](METHOD.md) · [Correctness and limitations](PROOF.md)

Stock and Repeat run Astropy. Prior and Current use the same Rust
FITS reader, row selection and writer. Current alone enables stable
byte sorting for Table.add_index. In the redshift case this scope
delegates to Astropy. The two 105,783-row jobs use the same names
and measurements in different input orders.

Times are median milliseconds. Ratios are medians of 32 pairs, with
95% intervals from resampling rounds within four fixed hosts. A control
interval outside 0.95–1.05 suppresses both speedups for that row.

## Elapsed time

| Rows | Stage | Stock | Repeat | Prior | Current | Stock / Repeat |
|---:|---|---:|---:|---:|---:|---|
| 10,000 (catalog) | Read FITS | 3.607 | 3.529 | 3.735 | 3.710 | 1.00462× [0.99291, 1.01529] |
| 10,000 (catalog) | Build index | 0.363 | 0.359 | 0.368 | 0.357 | 1.01056× [0.98880, 1.01635] |
| 10,000 (catalog) | Table.loc | 253.194 | 253.141 | 1.603 | 1.567 | 1.00097× [0.99626, 1.00250] |
| 10,000 (catalog) | Write FITS | 5.678 | 5.689 | 3.547 | 3.508 | 0.99672× [0.99134, 1.00197] |
| 10,000 (catalog) | FITS to FITS | 262.833 | 262.813 | 9.293 | 9.208 | 1.00107× [0.99653, 1.00225] |
| 105,783 (catalog) | Read FITS | 6.263 | 6.279 | 5.868 | 5.926 | 0.98751× [0.98085, 1.00251] |
| 105,783 (catalog) | Build index | 2.346 | 2.335 | 2.384 | 1.461 | 0.99177× [0.98259, 1.01087] |
| 105,783 (catalog) | Table.loc | 2753.116 | 2750.755 | 10.913 | 10.839 | 1.00091× [0.99955, 1.00290] |
| 105,783 (catalog) | Write FITS | 25.068 | 24.972 | 8.918 | 8.942 | 0.99980× [0.99477, 1.00284] |
| 105,783 (catalog) | FITS to FITS | 2783.995 | 2781.525 | 28.670 | 27.754 | 1.00092× [0.99960, 1.00279] |
| 528,915 (catalog) | Read FITS | 20.462 | 20.486 | 16.979 | 16.972 | 0.99989× [0.99042, 1.01065] |
| 528,915 (catalog) | Build index | 12.248 | 12.264 | 12.390 | 7.835 | 1.01004× [0.99391, 1.05045] |
| 528,915 (catalog) | Table.loc | 3384.669 | 3383.480 | 43.908 | 43.590 | 0.99949× [0.99685, 1.00589] |
| 528,915 (catalog) | Write FITS | 117.653 | 117.024 | 52.933 | 52.686 | 1.00379× [0.99699, 1.01258] |
| 528,915 (catalog) | FITS to FITS | 3536.655 | 3533.060 | 126.962 | 121.452 | 0.99980× [0.99738, 1.00613] |
| 105,783 (redshift) | Read FITS | 6.467 | 6.395 | 5.973 | 6.026 | 0.99852× [0.97840, 1.00872] |
| 105,783 (redshift) | Build index | 20.609 | 20.763 | 20.904 | 20.878 | 1.00174× [0.99620, 1.01883] |
| 105,783 (redshift) | Table.loc | 2762.964 | 2751.230 | 10.653 | 10.723 | 0.99910× [0.99709, 1.00747] |
| 105,783 (redshift) | Write FITS | 25.078 | 25.149 | 9.375 | 9.289 | 0.99601× [0.99194, 1.00555] |
| 105,783 (redshift) | FITS to FITS | 2814.768 | 2800.937 | 47.839 | 47.711 | 0.99973× [0.99715, 1.00732] |

| Rows | Stage | Stock / Current | Prior / Current | Verdicts |
|---:|---|---|---|---|
| 10,000 (catalog) | Read FITS | 0.978× [0.967, 0.990] | 1.011× [0.990, 1.019] | Inconclusive / Inconclusive |
| 10,000 (catalog) | Build index | 0.998× [0.961, 1.021] | 0.989× [0.975, 1.022] | Inconclusive / Inconclusive |
| 10,000 (catalog) | Table.loc | 169.375× [167.665, 170.382] | 1.018× [0.998, 1.030] | Faster / Inconclusive |
| 10,000 (catalog) | Write FITS | 1.620× [1.613, 1.648] | 0.999× [0.990, 1.006] | Faster / Inconclusive |
| 10,000 (catalog) | FITS to FITS | 29.229× [29.110, 29.404] | 1.006× [0.992, 1.015] | Faster / Inconclusive |
| 105,783 (catalog) | Read FITS | 1.050× [1.046, 1.071] | 0.991× [0.987, 0.997] | Faster / Inconclusive |
| 105,783 (catalog) | Build index | 1.607× [1.584, 1.633] | 1.634× [1.605, 1.649] | Faster / Faster |
| 105,783 (catalog) | Table.loc | 257.713× [256.945, 261.827] | 1.010× [0.988, 1.029] | Faster / Inconclusive |
| 105,783 (catalog) | Write FITS | 2.727× [2.615, 2.807] | 1.002× [0.988, 1.010] | Faster / Inconclusive |
| 105,783 (catalog) | FITS to FITS | 105.373× [104.812, 105.696] | 1.039× [1.024, 1.047] | Faster / Inconclusive |
| 528,915 (catalog) | Read FITS | 1.173× [1.165, 1.190] | 0.999× [0.992, 1.007] | Faster / Inconclusive |
| 528,915 (catalog) | Build index | — | — | Unstable / Unstable |
| 528,915 (catalog) | Table.loc | 79.118× [76.137, 79.934] | 0.999× [0.979, 1.032] | Faster / Inconclusive |
| 528,915 (catalog) | Write FITS | 2.272× [2.256, 2.276] | 1.001× [0.994, 1.009] | Faster / Inconclusive |
| 528,915 (catalog) | FITS to FITS | 29.249× [29.159, 29.609] | 1.043× [1.025, 1.052] | Faster / Inconclusive |
| 105,783 (redshift) | Read FITS | 1.074× [1.067, 1.085] | 1.007× [0.996, 1.013] | Faster / Inconclusive |
| 105,783 (redshift) | Build index | 0.989× [0.977, 0.992] | 0.996× [0.991, 1.007] | Inconclusive / Inconclusive |
| 105,783 (redshift) | Table.loc | 262.626× [259.466, 279.164] | 1.004× [0.996, 1.016] | Faster / Inconclusive |
| 105,783 (redshift) | Write FITS | 2.642× [2.573, 2.687] | 1.009× [0.998, 1.019] | Faster / Inconclusive |
| 105,783 (redshift) | FITS to FITS | 59.647× [59.423, 60.626] | 1.003× [0.996, 1.017] | Faster / Inconclusive |

## Process CPU time

| Rows | Stage | Stock | Repeat | Prior | Current | Stock / Repeat |
|---:|---|---:|---:|---:|---:|---|
| 10,000 (catalog) | Read FITS | 3.606 | 3.528 | 3.734 | 3.710 | 1.00464× [0.99210, 1.01535] |
| 10,000 (catalog) | Build index | 0.364 | 0.360 | 0.369 | 0.358 | 1.01072× [0.98882, 1.01623] |
| 10,000 (catalog) | Table.loc | 253.181 | 253.113 | 1.604 | 1.569 | 1.00069× [0.99629, 1.00194] |
| 10,000 (catalog) | Write FITS | 5.673 | 5.690 | 3.548 | 3.509 | 0.99674× [0.99135, 1.00196] |
| 10,000 (catalog) | FITS to FITS | 262.809 | 262.776 | 9.291 | 9.206 | 1.00023× [0.99657, 1.00205] |
| 105,783 (catalog) | Read FITS | 6.262 | 6.278 | 5.867 | 5.917 | 0.98761× [0.98087, 1.00254] |
| 105,783 (catalog) | Build index | 2.347 | 2.336 | 2.384 | 1.462 | 0.99643× [0.98250, 1.01080] |
| 105,783 (catalog) | Table.loc | 2752.964 | 2750.255 | 10.915 | 10.836 | 1.00091× [0.99955, 1.00290] |
| 105,783 (catalog) | Write FITS | 25.067 | 24.974 | 8.921 | 8.944 | 1.00132× [0.99500, 1.00374] |
| 105,783 (catalog) | FITS to FITS | 2783.833 | 2781.019 | 28.668 | 27.744 | 1.00092× [0.99959, 1.00280] |
| 528,915 (catalog) | Read FITS | 20.462 | 20.482 | 16.896 | 16.950 | 0.99991× [0.99040, 1.01085] |
| 528,915 (catalog) | Build index | 12.244 | 12.266 | 12.392 | 7.837 | 1.01040× [0.99426, 1.05023] |
| 528,915 (catalog) | Table.loc | 3384.155 | 3382.767 | 43.911 | 43.593 | 0.99954× [0.99667, 1.00580] |
| 528,915 (catalog) | Write FITS | 117.655 | 117.021 | 52.936 | 52.689 | 1.00387× [0.99699, 1.01249] |
| 528,915 (catalog) | FITS to FITS | 3536.124 | 3532.331 | 126.954 | 121.443 | 0.99985× [0.99716, 1.00606] |
| 105,783 (redshift) | Read FITS | 6.466 | 6.395 | 5.971 | 6.025 | 0.99854× [0.97855, 1.00858] |
| 105,783 (redshift) | Build index | 20.610 | 20.764 | 20.906 | 20.880 | 1.00148× [0.99619, 1.01887] |
| 105,783 (redshift) | Table.loc | 2762.705 | 2751.023 | 10.646 | 10.726 | 0.99912× [0.99708, 1.00746] |
| 105,783 (redshift) | Write FITS | 25.079 | 25.145 | 9.377 | 9.292 | 0.99569× [0.99193, 1.00505] |
| 105,783 (redshift) | FITS to FITS | 2814.503 | 2800.724 | 47.835 | 47.709 | 0.99974× [0.99714, 1.00731] |

| Rows | Stage | Stock / Current | Prior / Current | Verdicts |
|---:|---|---|---|---|
| 10,000 (catalog) | Read FITS | 0.978× [0.967, 0.990] | 1.011× [0.990, 1.019] | Inconclusive / Inconclusive |
| 10,000 (catalog) | Build index | 0.998× [0.960, 1.020] | 0.997× [0.977, 1.022] | Inconclusive / Inconclusive |
| 10,000 (catalog) | Table.loc | 169.224× [167.538, 170.234] | 1.018× [0.998, 1.030] | Faster / Inconclusive |
| 10,000 (catalog) | Write FITS | 1.620× [1.612, 1.648] | 0.999× [0.990, 1.006] | Faster / Inconclusive |
| 10,000 (catalog) | FITS to FITS | 29.253× [29.112, 29.409] | 1.006× [0.992, 1.015] | Faster / Inconclusive |
| 105,783 (catalog) | Read FITS | 1.050× [1.046, 1.071] | 0.991× [0.987, 0.997] | Faster / Inconclusive |
| 105,783 (catalog) | Build index | 1.607× [1.583, 1.633] | 1.633× [1.604, 1.653] | Faster / Faster |
| 105,783 (catalog) | Table.loc | 257.652× [256.884, 261.918] | 1.010× [0.988, 1.029] | Faster / Inconclusive |
| 105,783 (catalog) | Write FITS | 2.727× [2.614, 2.807] | 1.001× [0.989, 1.010] | Faster / Inconclusive |
| 105,783 (catalog) | FITS to FITS | 105.403× [104.843, 105.699] | 1.039× [1.024, 1.047] | Faster / Inconclusive |
| 528,915 (catalog) | Read FITS | 1.173× [1.164, 1.190] | 1.000× [0.992, 1.007] | Faster / Inconclusive |
| 528,915 (catalog) | Build index | — | — | Unstable / Unstable |
| 528,915 (catalog) | Table.loc | 79.133× [76.127, 79.926] | 0.999× [0.979, 1.032] | Faster / Inconclusive |
| 528,915 (catalog) | Write FITS | 2.271× [2.255, 2.276] | 1.003× [0.997, 1.009] | Faster / Inconclusive |
| 528,915 (catalog) | FITS to FITS | 29.249× [29.158, 29.594] | 1.043× [1.027, 1.052] | Faster / Inconclusive |
| 105,783 (redshift) | Read FITS | 1.074× [1.067, 1.085] | 1.007× [0.996, 1.013] | Faster / Inconclusive |
| 105,783 (redshift) | Build index | 0.989× [0.977, 0.992] | 0.996× [0.991, 1.007] | Inconclusive / Inconclusive |
| 105,783 (redshift) | Table.loc | 262.563× [259.405, 279.065] | 1.004× [0.995, 1.016] | Faster / Inconclusive |
| 105,783 (redshift) | Write FITS | 2.642× [2.573, 2.686] | 1.009× [0.998, 1.019] | Faster / Inconclusive |
| 105,783 (redshift) | FITS to FITS | 59.644× [59.420, 60.641] | 1.003× [0.996, 1.017] | Faster / Inconclusive |

## Host medians

Elapsed milliseconds for the full job. Peak process RSS includes input
preparation, all arms and verification. The last two columns show the
median paired speedup for this host and the count of rounds above 100×.
These are descriptive checks of variation across hosts.

| Host | Rows | Stock | Repeat | Prior | Current | Peak MiB | Stock / Current | Above 100× |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| [0](host0.json) Intel(R) Xeon(R) 6975P-C | 10,000 (catalog) | 231.715 | 230.578 | 8.266 | 8.227 | 94.9 | 28.23× | 0 / 8 |
| [0](host0.json) Intel(R) Xeon(R) 6975P-C | 105,783 (catalog) | 2393.922 | 2402.881 | 26.412 | 25.607 | 138.1 | 93.23× | 0 / 8 |
| [0](host0.json) Intel(R) Xeon(R) 6975P-C | 528,915 (catalog) | 3014.607 | 2991.289 | 114.935 | 111.112 | 327.5 | 27.12× | 0 / 8 |
| [0](host0.json) Intel(R) Xeon(R) 6975P-C | 105,783 (redshift) | 2408.997 | 2397.837 | 43.571 | 43.405 | 138.0 | 55.55× | 0 / 8 |
| [1](host1.json) Intel(R) Xeon(R) 6975P-C | 10,000 (catalog) | 230.030 | 229.986 | 8.498 | 8.379 | 94.7 | 27.38× | 0 / 8 |
| [1](host1.json) Intel(R) Xeon(R) 6975P-C | 105,783 (catalog) | 2464.702 | 2458.827 | 29.387 | 28.140 | 136.5 | 87.82× | 0 / 8 |
| [1](host1.json) Intel(R) Xeon(R) 6975P-C | 528,915 (catalog) | 3053.480 | 3055.762 | 123.255 | 116.629 | 326.9 | 26.22× | 0 / 8 |
| [1](host1.json) Intel(R) Xeon(R) 6975P-C | 105,783 (redshift) | 2433.398 | 2432.560 | 47.839 | 47.543 | 138.1 | 51.13× | 0 / 8 |
| [2](host2.json) AMD EPYC 9V74 80-Core Processor | 10,000 (catalog) | 294.865 | 294.378 | 10.009 | 9.833 | 94.5 | 29.99× | 0 / 8 |
| [2](host2.json) AMD EPYC 9V74 80-Core Processor | 105,783 (catalog) | 3112.340 | 3116.153 | 27.761 | 27.245 | 137.2 | 113.74× | 8 / 8 |
| [2](host2.json) AMD EPYC 9V74 80-Core Processor | 528,915 (catalog) | 4055.380 | 4023.504 | 134.512 | 126.887 | 327.5 | 31.84× | 0 / 8 |
| [2](host2.json) AMD EPYC 9V74 80-Core Processor | 105,783 (redshift) | 3233.109 | 3242.675 | 49.477 | 50.042 | 138.0 | 64.92× | 0 / 8 |
| [3](host3.json) AMD EPYC 7763 64-Core Processor | 10,000 (catalog) | 413.019 | 413.604 | 10.942 | 10.989 | 92.6 | 37.67× | 0 / 8 |
| [3](host3.json) AMD EPYC 7763 64-Core Processor | 105,783 (catalog) | 4187.248 | 4171.198 | 29.061 | 28.310 | 136.7 | 148.12× | 8 / 8 |
| [3](host3.json) AMD EPYC 7763 64-Core Processor | 528,915 (catalog) | 5205.411 | 5222.199 | 130.621 | 126.409 | 326.3 | 41.44× | 0 / 8 |
| [3](host3.json) AMD EPYC 7763 64-Core Processor | 105,783 (redshift) | 4211.318 | 4214.085 | 49.765 | 48.513 | 136.7 | 86.63× | 0 / 8 |
