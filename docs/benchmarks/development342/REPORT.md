# ZTF DR24 sky positions in radians and Galactic coordinates

[Commit 9c4ed00](https://github.com/BowangLan/rastropy/tree/9c4ed00a268dca027698a9e1d00448bb779a8076) ·
[Hosted runs](https://github.com/BowangLan/rastropy/actions/runs/50345947593) ·
[Protocol](METHOD.md) · [Parity checks](PROOF.md)

The times are medians in milliseconds. Stock and repeat are Astropy.
Prior is Rastropy at 8fd4ce2. Current includes the new constructor path.
Array is a separate vectorized Astropy control. The full clock contains
preparation, collection and the Galactic transform. Ratios are medians
of eight within-host ratios with 95% bootstrap intervals. Unstable stock
controls suppress speed claims. The raw ratios remain here for inspection.

## Elapsed time in milliseconds

### Quantity collection

| Positions | Stock | Repeat | Prior | Current | Array | Stock / current | Prior / current | Stock / repeat | vs stock | vs prior |
|---:|---:|---:|---:|---:|---:|---|---|---|---|---|
| 16,384 | 33.7261 | 33.2794 | 1.3676 | 0.8756 | 0.0492 | 40.211× [33.787, 47.199] | 1.707× [1.502, 2.146] | 1.018× [0.986, 1.041] | Faster | Faster |
| 131,072 | 467.9295 | 466.7801 | 12.1040 | 7.1982 | 0.1187 | 62.465× [60.197, 72.596] | 1.767× [1.470, 2.005] | 1.000× [0.987, 1.028] | Faster | Faster |
| 899,259 | 3,020.0435 | 2,915.2585 | 90.3837 | 45.6638 | 0.6599 | 69.151× [57.221, 74.137] | 2.169× [1.669, 2.457] | 1.000× [0.991, 1.019] | Faster | Faster |

### Full catalog

| Positions | Stock | Repeat | Prior | Current | Array | Stock / current | Prior / current | Stock / repeat | vs stock | vs prior |
|---:|---:|---:|---:|---:|---:|---|---|---|---|---|
| 16,384 | 56.1085 | 56.7842 | 24.4367 | 23.2995 | 5.8234 | 2.363× [2.317, 2.508] | 1.035× [1.008, 1.068] | 1.005× [0.968, 1.035] | Faster | Inconclusive |
| 131,072 | 709.5324 | 710.9026 | 246.0741 | 247.4689 | 20.9484 | 2.826× [2.738, 2.883] | 1.002× [0.989, 1.031] | 1.003× [0.997, 1.022] | Faster | Inconclusive |
| 899,259 | 5,107.4210 | 5,000.2557 | 2,123.0589 | 2,134.3195 | 133.5617 | 2.370× [2.347, 2.420] | 1.016× [0.997, 1.033] | 0.996× [0.986, 1.013] | Faster | Inconclusive |

### Reading and preparing measurements

| Positions | Stock | Repeat | Prior | Current | Array | Stock / current | Prior / current | Stock / repeat | vs stock | vs prior |
|---:|---:|---:|---:|---:|---:|---|---|---|---|---|
| 16,384 | 19.2586 | 20.3753 | 20.0166 | 19.2548 | 2.8884 | 0.984× [0.981, 1.064] | 1.011× [0.978, 1.052] | 0.988× [0.957, 1.053] | Unstable | Unstable |
| 131,072 | 224.9102 | 227.2816 | 218.2486 | 223.1088 | 4.1665 | 0.997× [0.988, 1.011] | 0.986× [0.966, 1.017] | 1.012× [0.991, 1.046] | Inconclusive | Inconclusive |
| 899,259 | 1,960.1143 | 1,987.9180 | 1,930.9029 | 1,988.0853 | 21.4962 | 0.991× [0.979, 1.003] | 0.995× [0.974, 1.009] | 0.994× [0.970, 1.014] | Inconclusive | Inconclusive |

## Process CPU time in milliseconds

### Quantity collection

| Positions | Stock | Repeat | Prior | Current | Array | Stock / current | Prior / current | Stock / repeat | vs stock | vs prior |
|---:|---:|---:|---:|---:|---:|---|---|---|---|---|
| 16,384 | 33.7282 | 33.2774 | 1.3689 | 0.8767 | 0.0493 | 40.180× [33.754, 47.128] | 1.706× [1.502, 2.145] | 1.018× [0.987, 1.041] | Faster | Faster |
| 131,072 | 467.9149 | 466.7327 | 12.1026 | 7.1952 | 0.1189 | 62.442× [60.174, 72.560] | 1.767× [1.470, 2.005] | 1.000× [0.987, 1.028] | Faster | Faster |
| 899,259 | 3,019.8244 | 2,915.0692 | 90.3783 | 45.3871 | 0.6607 | 69.561× [57.224, 74.119] | 2.182× [1.669, 2.457] | 1.000× [0.991, 1.019] | Faster | Faster |

### Full catalog

| Positions | Stock | Repeat | Prior | Current | Array | Stock / current | Prior / current | Stock / repeat | vs stock | vs prior |
|---:|---:|---:|---:|---:|---:|---|---|---|---|---|
| 16,384 | 56.1010 | 56.7789 | 24.4353 | 23.2987 | 5.8226 | 2.362× [2.318, 2.508] | 1.035× [1.009, 1.069] | 1.005× [0.967, 1.035] | Faster | Inconclusive |
| 131,072 | 709.4954 | 710.8364 | 246.0587 | 247.4384 | 20.9474 | 2.826× [2.738, 2.884] | 1.002× [0.989, 1.031] | 1.003× [0.997, 1.022] | Faster | Inconclusive |
| 899,259 | 5,107.0305 | 4,999.7296 | 2,122.8193 | 2,133.7378 | 133.5463 | 2.369× [2.347, 2.420] | 1.015× [0.997, 1.033] | 0.996× [0.986, 1.013] | Faster | Inconclusive |

### Reading and preparing measurements

| Positions | Stock | Repeat | Prior | Current | Array | Stock / current | Prior / current | Stock / repeat | vs stock | vs prior |
|---:|---:|---:|---:|---:|---:|---|---|---|---|---|
| 16,384 | 19.2526 | 20.3751 | 20.0163 | 19.2546 | 2.8873 | 0.984× [0.981, 1.064] | 1.011× [0.978, 1.052] | 0.987× [0.957, 1.053] | Unstable | Unstable |
| 131,072 | 224.8912 | 227.2663 | 218.2320 | 223.0796 | 4.1656 | 0.997× [0.988, 1.012] | 0.986× [0.966, 1.017] | 1.011× [0.991, 1.046] | Inconclusive | Inconclusive |
| 899,259 | 1,959.9417 | 1,987.6206 | 1,930.6706 | 1,987.7926 | 21.4962 | 0.991× [0.979, 1.002] | 0.995× [0.974, 1.009] | 0.994× [0.970, 1.014] | Inconclusive | Inconclusive |

## Process high-water mark

Peaks include earlier arms, all sizes, warmup and out-of-band validation.

| Host | CPU model | Peak MiB |
|---:|---|---:|
| [0](slot0.json) | Intel(R) Xeon(R) 6975P-C | 1346.1 |
| [1](slot1.json) | Intel(R) Xeon(R) 6973P-C | 1346.2 |
| [2](slot2.json) | Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz | 1346.1 |
| [3](slot3.json) | AMD EPYC 7763 64-Core Processor | 1344.9 |
| [4](slot4.json) | AMD EPYC 9V74 80-Core Processor | 1346.2 |
| [5](slot5.json) | Intel(R) Xeon(R) 6975P-C | 1346.1 |
| [6](slot6.json) | AMD EPYC 9V74 80-Core Processor | 1345.9 |
| [7](slot7.json) | AMD EPYC 9V74 80-Core Processor | 1345.9 |
