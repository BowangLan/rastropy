# SDSS name selection and row gathering

[Four jobs](https://github.com/BowangLan/rastropy/actions/runs/50360850709) ·
[Measured code](https://github.com/BowangLan/rastropy/tree/4e19775c51406f3e2cf84555f589eec42e62efcf) ·
[Method](METHOD.md) · [Parity and assumptions](PROOF.md)

Times are median milliseconds across 32 paired rounds on four hosts.
Stock and Repeat use Astropy. Ordered enables the earlier binary searches
and indexed slicing. Rastropy also uses the new hash table of equal names.
The full job includes FITS input, index construction, selection and FITS
output. Selection includes lookup and gathering. Do not add the rows.

Each ratio is the median of paired ratios. Brackets give the 95% interval
conditional on the four hosts. Stock / Repeat must stay within 0.95–1.05.
An unstable repeat withholds speed claims. The two decisions compare
Rastropy to stock and to ordered search, respectively.

## Elapsed time

| Rows | Task | Stock | Repeat | Ordered | Rastropy | Stock / repeat |
|---:|---|---:|---:|---:|---:|---|
| 10,000 | Look up names | 381.661 | 380.909 | 1.912 | 0.916 | 1.000× [0.996, 1.003] |
| 10,000 | Gather rows | 13.724 | 13.969 | 1.513 | 1.512 | 0.993× [0.984, 0.999] |
| 10,000 | Select by name | 395.355 | 394.666 | 3.444 | 2.437 | 0.999× [0.997, 1.003] |
| 10,000 | FITS to FITS | 407.630 | 406.958 | 15.478 | 14.520 | 0.999× [0.998, 1.003] |
| 105,783 | Look up names | 4011.677 | 4009.283 | 32.340 | 9.908 | 0.999× [0.996, 1.002] |
| 105,783 | Gather rows | 156.339 | 154.508 | 12.359 | 11.575 | 1.006× [0.980, 1.023] |
| 105,783 | Select by name | 4183.187 | 4171.852 | 44.664 | 21.463 | 0.999× [0.995, 1.002] |
| 105,783 | FITS to FITS | 4216.870 | 4206.405 | 77.981 | 54.592 | 0.998× [0.995, 1.002] |
| 528,915 | Look up names | 4124.622 | 4130.602 | 83.287 | 26.340 | 1.001× [0.998, 1.004] |
| 528,915 | Gather rows | 842.387 | 838.534 | 108.346 | 112.133 | 1.004× [0.994, 1.013] |
| 528,915 | Select by name | 4984.076 | 4976.758 | 184.044 | 139.719 | 1.003× [1.000, 1.006] |
| 528,915 | FITS to FITS | 5145.602 | 5143.637 | 348.551 | 301.994 | 1.002× [0.999, 1.006] |

| Rows | Task | Stock / Rastropy | Ordered / Rastropy | Decisions |
|---:|---|---|---|---|
| 10,000 | Look up names | 409.906× [406.616, 412.712] | 2.128× [2.095, 2.136] | Faster / Faster |
| 10,000 | Gather rows | 9.021× [8.922, 9.139] | 1.007× [0.997, 1.025] | Faster / Inconclusive |
| 10,000 | Select by name | 160.194× [159.377, 161.707] | 1.436× [1.418, 1.445] | Faster / Faster |
| 10,000 | FITS to FITS | 27.916× [27.636, 28.094] | 1.077× [1.073, 1.083] | Faster / Faster |
| 105,783 | Look up names | 398.704× [394.621, 402.742] | 3.264× [3.245, 3.270] | Faster / Faster |
| 105,783 | Gather rows | 12.784× [12.258, 13.074] | 1.025× [1.007, 1.057] | Faster / Inconclusive |
| 105,783 | Select by name | 183.798× [177.140, 189.050] | 2.007× [1.963, 2.069] | Faster / Faster |
| 105,783 | FITS to FITS | 75.213× [74.096, 76.162] | 1.410× [1.368, 1.425] | Faster / Faster |
| 528,915 | Look up names | 143.418× [135.274, 149.962] | 2.963× [2.904, 3.148] | Faster / Faster |
| 528,915 | Gather rows | 7.618× [7.480, 7.834] | 0.974× [0.950, 0.992] | Faster / Inconclusive |
| 528,915 | Select by name | 35.688× [34.970, 36.102] | 1.361× [1.332, 1.386] | Faster / Faster |
| 528,915 | FITS to FITS | 16.451× [16.054, 16.735] | 1.193× [1.171, 1.205] | Faster / Faster |

## Process CPU time

| Rows | Task | Stock | Repeat | Ordered | Rastropy | Stock / repeat |
|---:|---|---:|---:|---:|---:|---|
| 10,000 | Look up names | 381.643 | 380.882 | 1.910 | 0.915 | 1.000× [0.998, 1.003] |
| 10,000 | Gather rows | 13.723 | 13.969 | 1.514 | 1.513 | 0.993× [0.984, 0.999] |
| 10,000 | Select by name | 395.335 | 394.639 | 3.442 | 2.436 | 0.999× [0.998, 1.003] |
| 10,000 | FITS to FITS | 407.609 | 406.928 | 15.477 | 14.519 | 0.999× [0.998, 1.003] |
| 105,783 | Look up names | 4009.370 | 4008.988 | 32.340 | 9.905 | 0.999× [0.996, 1.002] |
| 105,783 | Gather rows | 156.327 | 154.502 | 12.360 | 11.576 | 1.006× [0.980, 1.023] |
| 105,783 | Select by name | 4181.630 | 4171.574 | 44.665 | 21.457 | 0.999× [0.995, 1.002] |
| 105,783 | FITS to FITS | 4216.585 | 4206.120 | 77.970 | 54.591 | 0.998× [0.995, 1.002] |
| 528,915 | Look up names | 4124.085 | 4126.626 | 83.280 | 26.340 | 1.001× [0.998, 1.004] |
| 528,915 | Gather rows | 842.334 | 838.464 | 108.156 | 112.132 | 1.004× [0.994, 1.013] |
| 528,915 | Select by name | 4981.187 | 4976.360 | 183.491 | 139.701 | 1.003× [0.999, 1.006] |
| 528,915 | FITS to FITS | 5142.414 | 5143.227 | 347.989 | 301.958 | 1.002× [0.999, 1.006] |

| Rows | Task | Stock / Rastropy | Ordered / Rastropy | Decisions |
|---:|---|---|---|---|
| 10,000 | Look up names | 410.011× [407.084, 412.603] | 2.129× [2.095, 2.137] | Faster / Faster |
| 10,000 | Gather rows | 9.018× [8.920, 9.136] | 1.007× [0.997, 1.025] | Faster / Inconclusive |
| 10,000 | Select by name | 160.240× [159.394, 161.722] | 1.436× [1.418, 1.441] | Faster / Faster |
| 10,000 | FITS to FITS | 27.911× [27.637, 28.084] | 1.077× [1.073, 1.083] | Faster / Faster |
| 105,783 | Look up names | 398.244× [394.618, 402.264] | 3.265× [3.247, 3.270] | Faster / Faster |
| 105,783 | Gather rows | 12.782× [12.256, 13.072] | 1.025× [1.007, 1.057] | Faster / Inconclusive |
| 105,783 | Select by name | 183.784× [177.136, 189.041] | 2.007× [1.963, 2.069] | Faster / Faster |
| 105,783 | FITS to FITS | 75.140× [74.086, 76.147] | 1.410× [1.368, 1.424] | Faster / Faster |
| 528,915 | Look up names | 143.407× [136.049, 149.941] | 2.963× [2.903, 3.148] | Faster / Faster |
| 528,915 | Gather rows | 7.616× [7.480, 7.835] | 0.974× [0.950, 0.992] | Faster / Inconclusive |
| 528,915 | Select by name | 35.689× [34.961, 36.089] | 1.360× [1.332, 1.386] | Faster / Faster |
| 528,915 | FITS to FITS | 16.448× [16.054, 16.734] | 1.193× [1.171, 1.205] | Faster / Faster |

## Results on individual hosts

Median elapsed ratios within each host, comparing Astropy to Rastropy.
Variation between hosts is outside the pooled bootstrap intervals above.

| Host | Rows | Look up names | Select by name | FITS to FITS |
|---|---:|---:|---:|---:|
| 0 | 10,000 | 422.19× | 163.67× | 28.28× |
| 0 | 105,783 | 420.08× | 199.97× | 79.28× |
| 0 | 528,915 | 152.06× | 35.38× | 16.78× |
| 1 | 10,000 | 409.91× | 160.77× | 28.04× |
| 1 | 105,783 | 394.85× | 184.88× | 74.47× |
| 1 | 528,915 | 142.63× | 33.11× | 16.10× |
| 2 | 10,000 | 343.74× | 125.00× | 23.56× |
| 2 | 105,783 | 242.85× | 131.85× | 47.26× |
| 2 | 528,915 | 117.03× | 36.76× | 13.12× |
| 3 | 10,000 | 414.82× | 160.62× | 27.65× |
| 3 | 105,783 | 406.87× | 191.50× | 77.22× |
| 3 | 528,915 | 162.48× | 37.34× | 17.87× |

## Host measurements

Each entry gives median elapsed milliseconds for stock, repeat, ordered
and Rastropy in that order. Peak RSS is the high-water mark in MiB
across all four configurations in that process, including validation.

| Host | Rows | Gather rows | FITS job | Peak MiB |
|---|---:|---|---|---:|
| [0](host0.json) AMD EPYC 7763 64-Core Processor | 10,000 | 14.28 / 14.42 / 1.56 / 1.53 | 414.13 / 414.22 / 15.78 / 14.60 | 92.5 |
| [0](host0.json) AMD EPYC 7763 64-Core Processor | 105,783 | 158.27 / 154.50 / 12.39 / 11.66 | 4350.35 / 4347.75 / 77.35 / 54.73 | 137.2 |
| [0](host0.json) AMD EPYC 7763 64-Core Processor | 528,915 | 879.32 / 850.79 / 112.83 / 114.04 | 5149.28 / 5139.86 / 366.07 / 306.92 | 337.3 |
| [1](host1.json) AMD EPYC 7763 64-Core Processor | 10,000 | 13.72 / 14.00 / 1.52 / 1.51 | 405.48 / 403.84 / 15.35 / 14.42 | 93.2 |
| [1](host1.json) AMD EPYC 7763 64-Core Processor | 105,783 | 161.19 / 162.98 / 13.11 / 12.25 | 4135.14 / 4162.07 / 80.84 / 55.58 | 136.5 |
| [1](host1.json) AMD EPYC 7763 64-Core Processor | 528,915 | 872.46 / 867.86 / 115.81 / 122.81 | 5162.93 / 5157.56 / 377.56 / 321.01 | 338.0 |
| [2](host2.json) Intel(R) Xeon(R) 6975P-C | 10,000 | 8.34 / 8.39 / 1.18 / 1.15 | 230.79 / 231.98 / 10.84 / 9.74 | 93.8 |
| [2](host2.json) Intel(R) Xeon(R) 6975P-C | 105,783 | 101.29 / 101.82 / 8.76 / 8.70 | 2430.58 / 2432.84 / 66.26 / 51.67 | 137.8 |
| [2](host2.json) Intel(R) Xeon(R) 6975P-C | 528,915 | 501.44 / 506.54 / 60.31 / 58.62 | 3057.15 / 3054.68 / 297.87 / 233.51 | 338.6 |
| [3](host3.json) AMD EPYC 7763 64-Core Processor | 10,000 | 13.76 / 13.88 / 1.57 / 1.55 | 410.28 / 411.14 / 15.97 / 14.91 | 92.5 |
| [3](host3.json) AMD EPYC 7763 64-Core Processor | 105,783 | 163.42 / 161.78 / 12.68 / 12.22 | 4237.38 / 4239.52 / 78.46 / 55.19 | 136.6 |
| [3](host3.json) AMD EPYC 7763 64-Core Processor | 528,915 | 834.03 / 835.81 / 103.17 / 108.58 | 5157.69 / 5159.31 / 331.67 / 288.61 | 337.2 |
