# Kepler-69 paired timings

Each tier uses the same star. Setup and timing rules are in the [protocol](METHOD.md).
The peak is the process high-water mark across the three arms.

| Tier | Quarters | Points | Stock candidates | Edges | Peak MiB |
|---|---:|---:|---:|---:|---:|
| [medium](medium.json) | 2 | 5,123 | 13,125,126 | 36 | 80.0 |
| [large](large.json) | 5 | 16,554 | 137,025,735 | 90 | 80.0 |
| [super](super.json) | 17 | 58,938 | 1,736,873,391 | 328 | 89.3 |

Times are medians in milliseconds. Ratios are medians of the paired ratios
with 95% bootstrap intervals. Stock B is the repeat of stock A.

## FITS to ECSV, wall time

| Tier | Stock A | Stock B | Rastropy | A / Rastropy | A / B | Verdict |
|---|---:|---:|---:|---:|---:|---|
| medium | 358.733 | 359.290 | 13.317 | 27.121× [26.759, 27.402] | 0.998× [0.994, 1.004] | Faster |
| large | 1,949.369 | 1,952.673 | 32.028 | 60.983× [60.868, 61.182] | 0.999× [0.996, 1.004] | Faster |
| super | 20,221.815 | 20,234.474 | 149.268 | 135.690× [132.346, 136.136] | 0.999× [0.997, 1.002] | Clears 100× |

## FITS to ECSV, process CPU time

| Tier | Stock A | Stock B | Rastropy | A / Rastropy | A / B | Verdict |
|---|---:|---:|---:|---:|---:|---|
| medium | 358.702 | 359.211 | 13.317 | 27.118× [26.757, 27.399] | 0.998× [0.994, 1.004] | Faster |
| large | 1,949.252 | 1,952.508 | 32.028 | 60.993× [60.864, 61.177] | 0.999× [0.996, 1.004] | Faster |
| super | 20,220.774 | 20,231.108 | 149.259 | 135.662× [132.353, 136.129] | 0.999× [0.997, 1.002] | Clears 100× |

## Segmentation, wall time

| Tier | Stock A | Stock B | Rastropy | A / Rastropy | A / B | Verdict |
|---|---:|---:|---:|---:|---:|---|
| medium | 347.111 | 347.875 | 2.163 | 161.254× [160.075, 162.059] | 0.996× [0.994, 1.005] | Clears 100× |
| large | 1,925.009 | 1,928.183 | 7.402 | 260.164× [259.996, 260.606] | 0.999× [0.996, 1.002] | Clears 100× |
| super | 20,113.103 | 20,126.202 | 41.081 | 489.855× [488.303, 491.884] | 0.999× [0.997, 1.003] | Clears 100× |

## Segmentation, process CPU time

| Tier | Stock A | Stock B | Rastropy | A / Rastropy | A / B | Verdict |
|---|---:|---:|---:|---:|---:|---|
| medium | 347.082 | 347.798 | 2.162 | 161.363× [160.137, 162.090] | 0.996× [0.994, 1.005] | Clears 100× |
| large | 1,924.903 | 1,928.018 | 7.402 | 260.162× [260.005, 260.603] | 0.999× [0.996, 1.002] | Clears 100× |
| super | 20,112.068 | 20,123.442 | 41.081 | 489.822× [488.389, 491.891] | 0.999× [0.997, 1.002] | Clears 100× |
