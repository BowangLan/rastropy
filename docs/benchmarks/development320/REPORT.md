# H.E.S.S. Crab tutorial and normalization scans

[Measured source](https://github.com/BowangLan/rastropy/tree/acddab646fbb6cb7188076499d632bd7cb1201ae) ·
[Eight runner jobs](https://github.com/BowangLan/rastropy/actions/runs/50240304122) ·
[Protocol](METHOD.md) · [Observer limits](PROOF.md)

Both stock configurations run without Rastropy. Prior uses the sensitivity and
covariance scopes plus WStat. Rastropy adds shared model lookup on the same wheel.
Times are medians. Ratios use the median
of within-runner ratios with paired 95% bootstrap intervals. Hosts vary.

## Elapsed seconds

| Case | Stock | Repeat | Prior | Rastropy | Stock / Rastropy | Prior / Rastropy | Stock / repeat | vs stock | vs Prior |
|---|---:|---:|---:|---:|---|---|---|---|---|
| Full tutorial | 108.662 | 108.522 | 20.992 | 17.577 | 6.191× [6.156, 6.265] | 1.186× [1.147, 1.210] | 0.999× [0.996, 1.006] | Faster | Faster |
| Both flux estimates | 100.192 | 100.075 | 13.333 | 10.077 | 9.948× [9.743, 10.155] | 1.331× [1.256, 1.360] | 0.998× [0.996, 1.006] | Faster | Faster |
| Other statements and scope | 8.471 | 8.447 | 7.659 | 7.643 | 1.124× [1.114, 1.133] | 0.998× [0.980, 1.004] | 0.999× [0.993, 1.009] | Faster | Inconclusive |

## Process CPU seconds

| Case | Stock | Repeat | Prior | Rastropy | Stock / Rastropy | Prior / Rastropy | Stock / repeat | vs stock | vs Prior |
|---|---:|---:|---:|---:|---|---|---|---|---|
| Full tutorial | 108.640 | 108.502 | 20.985 | 17.572 | 6.192× [6.159, 6.265] | 1.186× [1.147, 1.209] | 0.999× [0.996, 1.006] | Faster | Faster |
| Both flux estimates | 100.173 | 100.056 | 13.327 | 10.074 | 9.948× [9.752, 10.157] | 1.331× [1.257, 1.359] | 0.998× [0.996, 1.006] | Faster | Faster |
| Other statements and scope | 8.468 | 8.446 | 7.658 | 7.642 | 1.124× [1.114, 1.133] | 0.998× [0.980, 1.004] | 0.999× [0.993, 1.009] | Faster | Inconclusive |

## Individual timed visits

Full elapsed seconds and peak RSS in MiB. Each link includes the warmup
and all timed records from one job. Peak RSS covers the entire process in the same order.
The last four columns count native and delegated WStat calls and shared
and delegated model reads with the new scopes.

| Job | CPU | Stock | Repeat | Prior | Rastropy | MiB | WStat | Ref | Shared | Other |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|---:|
| [0](slot0.json) | AMD EPYC 9V74 80-Core Processor | 98.613 | 98.444 | 18.330 | 15.976 | 283.9 / 283.8 / 292.3 / 292.8 | 21,940 | 936 | 15,072 | 6,685 |
| [1](slot1.json) | AMD EPYC 9V74 80-Core Processor | 98.504 | 97.498 | 18.421 | 16.155 | 284.0 / 284.0 / 292.2 / 292.6 | 21,940 | 936 | 15,072 | 6,685 |
| [2](slot2.json) | AMD EPYC 7763 64-Core Processor | 142.177 | 143.650 | 27.696 | 22.892 | 284.2 / 283.9 / 292.3 / 292.4 | 22,636 | 928 | 15,129 | 7,144 |
| [3](slot3.json) | INTEL(R) XEON(R) PLATINUM 8573C | 117.409 | 116.723 | 22.688 | 18.998 | 284.0 / 283.9 / 292.8 / 292.5 | 21,940 | 936 | 15,072 | 6,685 |
| [4](slot4.json) | AMD EPYC 9V74 80-Core Processor | 97.372 | 97.679 | 18.047 | 15.543 | 283.7 / 283.6 / 292.3 / 292.4 | 21,940 | 936 | 15,072 | 6,685 |
| [5](slot5.json) | AMD EPYC 7763 64-Core Processor | 143.119 | 143.455 | 27.390 | 23.249 | 283.9 / 283.9 / 292.3 / 292.0 | 22,636 | 928 | 15,129 | 7,144 |
| [6](slot6.json) | INTEL(R) XEON(R) PLATINUM 8573C | 99.916 | 100.322 | 19.296 | 16.109 | 283.7 / 284.0 / 292.4 / 292.8 | 21,940 | 936 | 15,072 | 6,685 |
| [7](slot7.json) | AMD EPYC 7763 64-Core Processor | 143.357 | 143.384 | 27.121 | 22.300 | 283.9 / 283.5 / 292.5 / 292.5 | 22,636 | 928 | 15,129 | 7,144 |

## Scaling on tiled spectra

[Construction](SCALING.md) · [All records](hosted.json) ·
[Measured source](https://github.com/BowangLan/rastropy/tree/11ea2fd1b5bd96e6aeb0f57e8f8baafad4082104) ·
[Runner](https://github.com/BowangLan/rastropy/actions/runs/50240677545)

Twelve paired rounds on one INTEL(R) XEON(R) PLATINUM 8573C. Each spectrum cycles the same six
observed bins. Prior enables covariance blocks. Rastropy adds shared model
lookup. Both also use WStat acceleration during the profile. These synthetic
tests add no project votes.

### 128 Datasets.models reads in elapsed milliseconds

| Case | Stock | Repeat | Prior | Rastropy | Stock / Rastropy | Prior / Rastropy | Stock / repeat | vs stock | vs Prior |
|---|---:|---:|---:|---:|---|---|---|---|---|
| 4 spectra · 24 bins | 87.480 | 87.571 | 32.941 | 4.648 | 18.840× [18.590, 19.039] | 7.061× [7.002, 7.155] | 0.996× [0.993, 1.002] | Faster | Faster |
| 16 spectra · 8,192 bins | 89.707 | 89.603 | 34.534 | 4.903 | 18.323× [18.218, 18.482] | 7.039× [7.022, 7.092] | 1.000× [0.992, 1.009] | Faster | Faster |
| 64 spectra · 131,072 bins | 94.501 | 94.508 | 39.383 | 5.880 | 16.148× [16.000, 16.204] | 6.751× [6.648, 6.838] | 1.002× [0.999, 1.007] | Faster | Faster |
| 256 spectra · 1,048,576 bins | 116.659 | 115.654 | 60.507 | 9.809 | 11.822× [11.766, 11.865] | 6.127× [6.104, 6.215] | 1.009× [1.002, 1.012] | Faster | Faster |

### 128 Datasets.models reads in CPU milliseconds

| Case | Stock | Repeat | Prior | Rastropy | Stock / Rastropy | Prior / Rastropy | Stock / repeat | vs stock | vs Prior |
|---|---:|---:|---:|---:|---|---|---|---|---|
| 4 spectra · 24 bins | 87.486 | 87.556 | 32.899 | 4.653 | 18.821× [18.569, 19.022] | 7.054× [6.995, 7.149] | 0.996× [0.994, 1.002] | Faster | Faster |
| 16 spectra · 8,192 bins | 89.709 | 89.605 | 34.541 | 4.907 | 18.297× [18.202, 18.464] | 7.034× [7.016, 7.086] | 1.000× [0.992, 1.009] | Faster | Faster |
| 64 spectra · 131,072 bins | 94.503 | 94.514 | 39.390 | 5.885 | 16.137× [15.986, 16.192] | 6.747× [6.641, 6.833] | 1.002× [0.999, 1.007] | Faster | Faster |
| 256 spectra · 1,048,576 bins | 116.661 | 115.652 | 60.514 | 9.814 | 11.816× [11.765, 11.858] | 6.128× [6.102, 6.213] | 1.009× [1.002, 1.012] | Faster | Faster |

### Fit.stat_profile with 12 trial normalizations in elapsed milliseconds

| Case | Stock | Repeat | Prior | Rastropy | Stock / Rastropy | Prior / Rastropy | Stock / repeat | vs stock | vs Prior |
|---|---:|---:|---:|---:|---|---|---|---|---|
| 4 spectra · 24 bins | 63.842 | 63.853 | 19.313 | 10.652 | 5.997× [5.940, 6.065] | 1.822× [1.802, 1.840] | 0.998× [0.986, 1.007] | Faster | Faster |
| 16 spectra · 8,192 bins | 170.256 | 168.373 | 40.739 | 31.383 | 5.450× [5.391, 5.488] | 1.292× [1.283, 1.313] | 1.014× [1.005, 1.019] | Faster | Faster |
| 64 spectra · 131,072 bins | 655.544 | 655.529 | 151.050 | 140.975 | 4.658× [4.640, 4.673] | 1.068× [1.060, 1.080] | 1.001× [0.998, 1.006] | Faster | Faster |
| 256 spectra · 1,048,576 bins | 2,908.483 | 2,888.794 | 736.685 | 727.665 | 4.001× [3.966, 4.033] | 1.018× [1.006, 1.021] | 1.006× [1.002, 1.011] | Faster | Inconclusive |

### Fit.stat_profile with 12 trial normalizations in CPU milliseconds

| Case | Stock | Repeat | Prior | Rastropy | Stock / Rastropy | Prior / Rastropy | Stock / repeat | vs stock | vs Prior |
|---|---:|---:|---:|---:|---|---|---|---|---|
| 4 spectra · 24 bins | 63.828 | 63.854 | 19.322 | 10.658 | 5.993× [5.936, 6.060] | 1.822× [1.801, 1.839] | 0.998× [0.986, 1.007] | Faster | Faster |
| 16 spectra · 8,192 bins | 170.260 | 168.377 | 40.740 | 31.392 | 5.449× [5.389, 5.487] | 1.292× [1.282, 1.313] | 1.014× [1.005, 1.019] | Faster | Faster |
| 64 spectra · 131,072 bins | 655.524 | 655.446 | 151.045 | 140.978 | 4.658× [4.638, 4.672] | 1.068× [1.060, 1.080] | 1.001× [0.998, 1.006] | Faster | Faster |
| 256 spectra · 1,048,576 bins | 2,908.018 | 2,888.462 | 736.598 | 727.623 | 4.002× [3.966, 4.033] | 1.018× [1.006, 1.021] | 1.006× [1.002, 1.011] | Faster | Inconclusive |
