# Four-host SDSS measurements

[Public jobs](https://github.com/BowangLan/rastropy/actions/runs/50305228943) ·
[Measured code](https://github.com/BowangLan/rastropy/tree/6aba050ee99bc4d296a64eb2ab02f04254404d1e) ·
[Protocol](CONFIRM.md) · [Original experiment](REPORT.md) · [Parity](PROOF.md)

Each arm has 48 timed visits per size. Times are medians in milliseconds.
Speedups use the ratio within each round. The 95% bootstrap intervals
hold the four hosts fixed. Noisy repeat means the stock comparison missed
the stability threshold. The FITS job includes the row constructor.
The tuple and dictionary results are separate.

## Elapsed time

| Rows | Input | Stock | Repeat | Rastropy | Speedup | Stock / repeat | Decision |
|---:|---|---:|---:|---:|---|---|---|
| 10,000 | Astropy rows | 62.444 | 62.546 | 1.698 | 35.461× [34.071, 36.597] | 1.004× [0.997, 1.006] | Faster |
| 10,000 | FITS to FITS | 80.204 | 80.522 | 19.080 | 4.316× [4.206, 4.350] | 1.002× [0.997, 1.006] | Faster |
| 10,000 | Python tuples | 5.764 | 5.792 | 1.107 | 5.248× [5.120, 5.356] | 0.995× [0.988, 1.004] | Faster |
| 10,000 | Python dictionaries | 13.067 | 13.026 | 1.275 | 10.246× [10.047, 10.368] | 0.999× [0.997, 1.004] | Faster |
| 105,783 | Astropy rows | 922.765 | 948.253 | 31.358 | 28.012× [26.135, 30.939] | 1.006× [0.998, 1.014] | Faster |
| 105,783 | FITS to FITS | 1094.427 | 1110.582 | 191.607 | 5.834× [5.750, 5.921] | 1.006× [0.997, 1.012] | Faster |
| 105,783 | Python tuples | 58.790 | 58.879 | 8.150 | 7.362× [7.268, 7.606] | 0.996× [0.987, 1.003] | Faster |
| 105,783 | Python dictionaries | 136.599 | 136.111 | 9.764 | 13.975× [13.835, 14.184] | 1.000× [0.997, 1.005] | Faster |
| 528,915 | Astropy rows | 3834.107 | 3825.395 | 150.246 | 24.730× [24.033, 25.044] | 1.002× [1.000, 1.007] | Faster |
| 528,915 | FITS to FITS | 4727.171 | 4712.066 | 1051.978 | 4.505× [4.455, 4.535] | 1.005× [0.999, 1.009] | Faster |
| 528,915 | Python tuples | 318.806 | 320.061 | 39.775 | 8.193× [8.083, 8.430] | 1.004× [0.994, 1.007] | Faster |
| 528,915 | Python dictionaries | 689.954 | 681.372 | 47.830 | 14.404× [14.368, 14.470] | 1.001× [0.998, 1.006] | Faster |

## Process CPU time

| Rows | Input | Stock | Repeat | Rastropy | Speedup | Stock / repeat | Decision |
|---:|---|---:|---:|---:|---|---|---|
| 10,000 | Astropy rows | 62.440 | 62.547 | 1.698 | 35.467× [34.092, 36.604] | 1.004× [0.997, 1.007] | Faster |
| 10,000 | FITS to FITS | 80.193 | 80.522 | 19.078 | 4.316× [4.206, 4.351] | 1.002× [0.997, 1.006] | Faster |
| 10,000 | Python tuples | 5.762 | 5.791 | 1.106 | 5.254× [5.131, 5.365] | 0.995× [0.988, 1.003] | Faster |
| 10,000 | Python dictionaries | 13.062 | 13.019 | 1.274 | 10.244× [10.055, 10.378] | 0.999× [0.997, 1.003] | Faster |
| 105,783 | Astropy rows | 920.864 | 948.006 | 31.357 | 28.012× [26.126, 30.926] | 1.006× [0.998, 1.014] | Faster |
| 105,783 | FITS to FITS | 1094.222 | 1110.269 | 191.560 | 5.834× [5.751, 5.918] | 1.005× [0.997, 1.012] | Faster |
| 105,783 | Python tuples | 58.790 | 58.879 | 8.149 | 7.363× [7.268, 7.588] | 0.996× [0.987, 1.003] | Faster |
| 105,783 | Python dictionaries | 136.584 | 136.098 | 9.763 | 13.974× [13.834, 14.186] | 1.000× [0.997, 1.004] | Faster |
| 528,915 | Astropy rows | 3825.673 | 3823.395 | 148.815 | 24.869× [24.198, 25.207] | 1.002× [1.000, 1.007] | Faster |
| 528,915 | FITS to FITS | 4723.599 | 4707.266 | 1049.023 | 4.509× [4.462, 4.543] | 1.006× [0.999, 1.009] | Faster |
| 528,915 | Python tuples | 318.578 | 319.700 | 39.774 | 8.152× [8.080, 8.385] | 1.004× [0.993, 1.007] | Faster |
| 528,915 | Python dictionaries | 688.943 | 681.217 | 47.825 | 14.403× [14.353, 14.469] | 1.002× [0.998, 1.005] | Faster |

## Hosts

Each cell gives the median elapsed milliseconds for stock, stock
repeat and Rastropy on this host. Peak RSS in MiB is the process
high-water mark for a size, including preparation and output checks.

### [Host 0](host0.json) · Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz

| Rows | Astropy rows | FITS job | Tuples | Dictionaries | Peak MiB |
|---:|---|---|---|---|---:|
| 10,000 | 91.123 / 91.061 / 2.797 | 112.325 / 111.857 / 23.554 | 7.261 / 7.322 / 1.279 | 17.318 / 17.355 / 1.616 | 100.3 |
| 105,783 | 1235.749 / 1234.144 / 48.493 | 1429.413 / 1427.200 / 240.699 | 76.200 / 76.627 / 8.570 | 174.963 / 174.812 / 11.166 | 198.2 |
| 528,915 | 4720.343 / 4722.079 / 183.414 | 5821.431 / 5825.080 / 1284.366 | 402.524 / 402.172 / 41.110 | 863.766 / 868.418 / 53.179 | 639.0 |

### [Host 1](host1.json) · AMD EPYC 9V74 80-Core Processor

| Rows | Astropy rows | FITS job | Tuples | Dictionaries | Peak MiB |
|---:|---|---|---|---|---:|
| 10,000 | 61.424 / 62.300 / 1.615 | 78.108 / 79.289 / 17.973 | 5.786 / 5.815 / 1.093 | 12.644 / 12.685 / 1.230 | 99.9 |
| 105,783 | 773.454 / 750.958 / 24.262 | 917.428 / 899.065 / 169.891 | 58.321 / 58.793 / 8.030 | 133.428 / 133.283 / 9.549 | 198.1 |
| 528,915 | 3720.924 / 3681.658 / 161.608 | 4575.679 / 4562.474 / 1033.767 | 323.265 / 322.807 / 39.983 | 666.548 / 663.588 / 46.865 | 639.1 |

### [Host 2](host2.json) · INTEL(R) XEON(R) PLATINUM 8573C

| Rows | Astropy rows | FITS job | Tuples | Dictionaries | Peak MiB |
|---:|---|---|---|---|---:|
| 10,000 | 62.971 / 62.686 / 1.715 | 81.155 / 81.019 / 19.699 | 5.690 / 5.726 / 1.111 | 13.168 / 13.162 / 1.289 | 99.8 |
| 105,783 | 995.628 / 984.202 / 29.132 | 1165.445 / 1148.606 / 196.373 | 58.867 / 58.879 / 8.203 | 137.307 / 137.349 / 9.915 | 198.4 |
| 528,915 | 4005.725 / 3982.951 / 144.645 | 4922.592 / 4896.729 / 1056.384 | 315.465 / 318.021 / 39.605 | 695.602 / 694.713 / 47.912 | 639.0 |

### [Host 3](host3.json) · AMD EPYC 9V45 96-Core Processor

| Rows | Astropy rows | FITS job | Tuples | Dictionaries | Peak MiB |
|---:|---|---|---|---|---:|
| 10,000 | 44.903 / 42.622 / 1.505 | 60.096 / 56.406 / 14.420 | 4.362 / 4.360 / 0.904 | 8.653 / 8.495 / 1.149 | 100.0 |
| 105,783 | 756.040 / 766.053 / 37.747 | 888.571 / 891.565 / 158.644 | 40.533 / 40.240 / 5.281 | 89.539 / 88.182 / 7.324 | 198.3 |
| 528,915 | 2583.137 / 2588.324 / 135.680 | 3244.690 / 3244.675 / 795.689 | 245.107 / 236.161 / 27.835 | 450.240 / 446.476 / 37.203 | 638.8 |
