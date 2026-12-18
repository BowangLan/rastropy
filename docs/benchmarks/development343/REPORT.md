# ZTF DR24 position iteration and Galactic coordinates

[Commit e5ba315](https://github.com/BowangLan/rastropy/tree/e5ba3157a457c819c910f675aaaaf035a70cecdd) ·
[Hosted runs](https://github.com/BowangLan/rastropy/actions/runs/50351114340) ·
[Protocol](METHOD.md) · [Parity checks](PROOF.md)

The times are medians in milliseconds. Stock and repeat are Astropy.
Prior is Rastropy at 1211660. Current accelerates iteration as well.
The Astropy array control skips iteration (—). The full clock contains
preparation, collection and the Galactic transform. Ratios are medians
of eight within-host ratios with 95% bootstrap intervals. Unstable stock
controls suppress speed claims. The raw ratios remain here for inspection.

## Elapsed time in milliseconds

### Iterating over positions

| Positions | Stock | Repeat | Prior | Current | Array | Stock / current | Prior / current | Stock / repeat | vs stock | vs prior |
|---:|---:|---:|---:|---:|---:|---|---|---|---|---|
| 16,384 | 16.7655 | 16.9407 | 16.9838 | 15.1356 | — | 1.157× [1.094, 1.237] | 1.170× [1.079, 1.197] | 1.011× [0.980, 1.031] | Faster | Faster |
| 131,072 | 227.8007 | 223.6832 | 221.4426 | 205.9658 | — | 1.104× [1.054, 1.126] | 1.109× [1.055, 1.129] | 1.003× [0.992, 1.024] | Faster | Faster |
| 899,259 | 1,930.7753 | 1,939.4750 | 1,933.9765 | 1,845.2052 | — | 1.058× [1.030, 1.082] | 1.054× [1.035, 1.079] | 1.002× [0.990, 1.006] | Faster | Faster |

### Full catalog

| Positions | Stock | Repeat | Prior | Current | Array | Stock / current | Prior / current | Stock / repeat | vs stock | vs prior |
|---:|---:|---:|---:|---:|---:|---|---|---|---|---|
| 16,384 | 56.0024 | 55.5074 | 23.6623 | 21.6756 | 5.8236 | 2.632× [2.526, 2.688] | 1.099× [1.073, 1.136] | 1.009× [1.001, 1.011] | Faster | Faster |
| 131,072 | 748.2299 | 722.6267 | 249.5662 | 230.6055 | 20.6794 | 3.125× [2.963, 3.296] | 1.091× [1.049, 1.102] | 1.013× [0.990, 1.031] | Faster | Faster |
| 899,259 | 4,987.4695 | 5,010.9636 | 2,128.8697 | 2,026.3052 | 129.5768 | 2.461× [2.436, 2.591] | 1.048× [1.032, 1.069] | 1.003× [0.983, 1.015] | Faster | Inconclusive |

### Collecting positions in radians

| Positions | Stock | Repeat | Prior | Current | Array | Stock / current | Prior / current | Stock / repeat | vs stock | vs prior |
|---:|---:|---:|---:|---:|---:|---|---|---|---|---|
| 16,384 | 33.2923 | 32.7712 | 0.7656 | 0.8246 | 0.0480 | 40.325× [27.344, 53.079] | 0.977× [0.911, 1.061] | 1.003× [0.997, 1.031] | Faster | Inconclusive |
| 131,072 | 496.3609 | 480.2034 | 7.3560 | 6.5773 | 0.1030 | 75.698× [70.518, 93.034] | 1.008× [0.978, 1.134] | 1.016× [0.984, 1.031] | Faster | Inconclusive |
| 899,259 | 2,905.7965 | 2,854.9057 | 46.4074 | 42.4710 | 0.4594 | 66.862× [63.139, 86.571] | 0.969× [0.949, 1.137] | 1.003× [0.976, 1.036] | Faster | Inconclusive |

### Reading and preparing measurements

| Positions | Stock | Repeat | Prior | Current | Array | Stock / current | Prior / current | Stock / repeat | vs stock | vs prior |
|---:|---:|---:|---:|---:|---:|---|---|---|---|---|
| 16,384 | 19.5551 | 19.6817 | 19.7651 | 17.7983 | 2.7421 | 1.128× [1.089, 1.190] | 1.135× [1.082, 1.166] | 1.007× [0.988, 1.027] | Faster | Faster |
| 131,072 | 231.3239 | 227.0666 | 225.2237 | 209.4042 | 3.8779 | 1.102× [1.052, 1.126] | 1.107× [1.054, 1.119] | 1.006× [0.989, 1.020] | Faster | Faster |
| 899,259 | 1,951.6323 | 1,965.0007 | 1,960.8008 | 1,866.0605 | 21.9825 | 1.054× [1.037, 1.084] | 1.053× [1.034, 1.077] | 0.998× [0.992, 1.011] | Faster | Faster |

## Process CPU time in milliseconds

### Iterating over positions

| Positions | Stock | Repeat | Prior | Current | Array | Stock / current | Prior / current | Stock / repeat | vs stock | vs prior |
|---:|---:|---:|---:|---:|---:|---|---|---|---|---|
| 16,384 | 16.7659 | 16.9414 | 16.9837 | 15.1276 | — | 1.158× [1.094, 1.237] | 1.170× [1.079, 1.197] | 1.011× [0.980, 1.031] | Faster | Faster |
| 131,072 | 227.7782 | 223.6743 | 221.0466 | 205.9510 | — | 1.104× [1.054, 1.127] | 1.109× [1.055, 1.123] | 1.002× [0.991, 1.025] | Faster | Faster |
| 899,259 | 1,930.4424 | 1,939.2682 | 1,933.8223 | 1,845.0441 | — | 1.058× [1.030, 1.083] | 1.054× [1.035, 1.079] | 1.002× [0.992, 1.006] | Faster | Faster |

### Full catalog

| Positions | Stock | Repeat | Prior | Current | Array | Stock / current | Prior / current | Stock / repeat | vs stock | vs prior |
|---:|---:|---:|---:|---:|---:|---|---|---|---|---|
| 16,384 | 55.9873 | 55.5066 | 23.6613 | 21.6671 | 5.8219 | 2.632× [2.527, 2.688] | 1.099× [1.074, 1.136] | 1.009× [1.000, 1.011] | Faster | Faster |
| 131,072 | 748.1653 | 722.5676 | 248.8665 | 230.5906 | 20.6794 | 3.125× [2.966, 3.296] | 1.089× [1.049, 1.101] | 1.013× [0.990, 1.031] | Faster | Faster |
| 899,259 | 4,986.9375 | 5,005.4878 | 2,128.5830 | 2,026.1379 | 129.5775 | 2.461× [2.436, 2.592] | 1.048× [1.031, 1.069] | 1.003× [0.984, 1.015] | Faster | Inconclusive |

### Collecting positions in radians

| Positions | Stock | Repeat | Prior | Current | Array | Stock / current | Prior / current | Stock / repeat | vs stock | vs prior |
|---:|---:|---:|---:|---:|---:|---|---|---|---|---|
| 16,384 | 33.2915 | 32.7741 | 0.7660 | 0.8252 | 0.0481 | 40.286× [27.304, 52.986] | 0.977× [0.910, 1.062] | 1.003× [0.997, 1.031] | Faster | Inconclusive |
| 131,072 | 496.3174 | 480.1586 | 7.3578 | 6.5791 | 0.1033 | 75.664× [70.484, 92.972] | 1.008× [0.978, 1.134] | 1.016× [0.984, 1.031] | Faster | Inconclusive |
| 899,259 | 2,905.4834 | 2,849.9299 | 46.4101 | 42.4740 | 0.4600 | 66.852× [63.132, 86.579] | 0.969× [0.949, 1.137] | 1.003× [0.978, 1.036] | Faster | Inconclusive |

### Reading and preparing measurements

| Positions | Stock | Repeat | Prior | Current | Array | Stock / current | Prior / current | Stock / repeat | vs stock | vs prior |
|---:|---:|---:|---:|---:|---:|---|---|---|---|---|
| 16,384 | 19.5428 | 19.6791 | 19.7627 | 17.7887 | 2.7409 | 1.128× [1.090, 1.190] | 1.136× [1.082, 1.166] | 1.007× [0.988, 1.027] | Faster | Faster |
| 131,072 | 231.2974 | 227.0528 | 224.5271 | 209.3861 | 3.8775 | 1.102× [1.052, 1.126] | 1.105× [1.054, 1.120] | 1.006× [0.989, 1.020] | Faster | Faster |
| 899,259 | 1,951.3248 | 1,964.5602 | 1,960.5218 | 1,865.8977 | 21.9828 | 1.054× [1.037, 1.085] | 1.053× [1.034, 1.077] | 0.999× [0.992, 1.011] | Faster | Faster |

## Process high-water mark

Peaks include earlier arms, all sizes, warmup and out-of-band validation.

| Host | CPU model | Peak MiB |
|---:|---|---:|
| [0](slot0.json) | AMD EPYC 9V45 96-Core Processor | 1346.2 |
| [1](slot1.json) | AMD EPYC 7763 64-Core Processor | 1345.0 |
| [2](slot2.json) | INTEL(R) XEON(R) PLATINUM 8573C | 1346.2 |
| [3](slot3.json) | Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz | 1346.1 |
| [4](slot4.json) | AMD EPYC 9V74 80-Core Processor | 1346.3 |
| [5](slot5.json) | AMD EPYC 9V74 80-Core Processor | 1346.2 |
| [6](slot6.json) | Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz | 1345.7 |
| [7](slot7.json) | AMD EPYC 9V74 80-Core Processor | 1346.4 |
