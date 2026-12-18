# H.E.S.S. Crab tutorial and covariance scaling

[Measured source](https://github.com/BowangLan/rastropy/tree/4481165292120675290ff24d3f7288a4c69c7e16) ·
[Eight runner jobs](https://github.com/BowangLan/rastropy/actions/runs/50210905635) ·
[Protocol](METHOD.md) · [Observer limits](PROOF.md)

Both stock configurations run without Rastropy. Sensitivity uses the
existing ON/OFF search optimization. The last configuration adds covariance
operations on the same wheel. Times are medians. Ratios use the median
of within-runner ratios with paired 95% bootstrap intervals. Hosts vary.

## Elapsed seconds

| Case | Stock | Repeat | Sensitivity | Both scopes | Stock / both | Sensitivity / both | Stock / repeat | vs stock | vs Sensitivity |
|---|---:|---:|---:|---:|---|---|---|---|---|
| Full tutorial | 108.459 | 108.405 | 43.731 | 33.799 | 3.210× [3.200, 3.265] | 1.293× [1.262, 1.322] | 1.003× [0.993, 1.016] | Faster | Faster |
| Both flux estimates | 100.008 | 99.949 | 35.110 | 26.257 | 3.808× [3.781, 3.900] | 1.339× [1.302, 1.367] | 1.004× [0.993, 1.016] | Faster | Faster |
| Other statements and scope | 8.462 | 8.456 | 8.621 | 7.542 | 1.126× [1.115, 1.139] | 1.130× [1.124, 1.153] | 0.999× [0.991, 1.015] | Faster | Faster |

## Process CPU seconds

| Case | Stock | Repeat | Sensitivity | Both scopes | Stock / both | Sensitivity / both | Stock / repeat | vs stock | vs Sensitivity |
|---|---:|---:|---:|---:|---|---|---|---|---|
| Full tutorial | 108.432 | 108.386 | 43.722 | 33.788 | 3.210× [3.200, 3.265] | 1.292× [1.262, 1.322] | 1.003× [0.993, 1.016] | Faster | Faster |
| Both flux estimates | 99.982 | 99.931 | 35.103 | 26.248 | 3.808× [3.780, 3.901] | 1.337× [1.302, 1.368] | 1.004× [0.993, 1.016] | Faster | Faster |
| Other statements and scope | 8.461 | 8.455 | 8.620 | 7.540 | 1.126× [1.115, 1.139] | 1.130× [1.124, 1.154] | 0.999× [0.991, 1.015] | Faster | Faster |

## Individual timed visits

Full elapsed seconds and peak RSS in MiB. Each link includes the warmup
and all timed records from one job. Peak memory covers the entire process.

| Job | CPU | Stock | Repeat | Sensitivity | Both | Peak RSS in the same order | Reads | Writes |
|---|---|---:|---:|---:|---:|---|---:|---:|
| [0](slot0.json) | AMD EPYC 7763 64-Core Processor | 161.720 | 148.853 | 59.461 | 45.651 | 284.4 / 284.2 / 291.9 / 291.8 | 55,683 | 127,314 |
| [1](slot1.json) | Intel(R) Xeon(R) 6975P-C | 90.672 | 89.794 | 35.551 | 28.337 | 284.6 / 284.6 / 293.5 / 293.5 | 55,512 | 126,972 |
| [2](slot2.json) | INTEL(R) XEON(R) PLATINUM 8573C | 303.836 | 309.634 | 124.669 | 97.071 | 284.7 / 284.8 / 293.3 / 293.5 | 55,512 | 126,972 |
| [3](slot3.json) | AMD EPYC 7763 64-Core Processor | 141.996 | 142.342 | 58.423 | 44.291 | 284.5 / 284.4 / 292.2 / 291.9 | 55,683 | 127,314 |
| [4](slot4.json) | AMD EPYC 9V45 96-Core Processor | 72.159 | 72.246 | 29.337 | 22.101 | 284.5 / 284.6 / 293.4 / 293.1 | 55,512 | 126,972 |
| [5](slot5.json) | Intel(R) Xeon(R) 6975P-C | 89.508 | 88.830 | 35.458 | 27.940 | 284.3 / 284.6 / 293.5 / 293.5 | 55,512 | 126,972 |
| [6](slot6.json) | Intel(R) Xeon(R) 6975P-C | 90.764 | 89.355 | 35.236 | 27.946 | 284.8 / 284.5 / 293.1 / 293.2 | 55,512 | 126,972 |
| [7](slot7.json) | AMD EPYC 9V74 80-Core Processor | 126.154 | 127.017 | 51.912 | 39.260 | 284.2 / 284.3 / 291.8 / 292.1 | 55,683 | 127,314 |

## Repeated covariance blocks

[Construction and corrected zero check](SCALING.md) · [Hosted repeat protocol](HOSTED.md)

Median microseconds per read, variance change and write cycle over
12 paired rounds per host. Scoped uses covariance alone.
NumPy starts with prepared indices and omits the model objects.
These constructed matrices contribute no additional project votes.

### [Local records](scaling.json) on AMD EPYC Processor (with IBPB)

| Case | Stock | Repeat | NumPy | Scoped | Stock / scoped | NumPy / scoped | Stock / repeat | vs stock | vs NumPy |
|---|---:|---:|---:|---:|---|---|---|---|---|
| single | 279.897 | 270.309 | 62.220 | 37.267 | 7.699× [5.709, 8.532] | 1.830× [1.305, 1.927] | 0.984× [0.709, 1.104] | Unstable control | Unstable control |
| medium | 348.747 | 358.705 | 97.867 | 85.503 | 4.197× [3.734, 4.770] | 1.125× [0.995, 1.326] | 1.003× [0.887, 1.091] | Unstable control | Unstable control |
| large | 1,708.401 | 1,542.026 | 513.209 | 913.207 | 1.748× [1.518, 2.196] | 0.592× [0.497, 0.626] | 1.110× [0.906, 1.155] | Unstable control | Unstable control |
| super | 20,795.222 | 19,968.888 | 9,715.828 | 15,651.246 | 1.318× [0.954, 1.462] | 0.595× [0.515, 0.692] | 1.008× [0.832, 1.098] | Unstable control | Unstable control |

### [Hosted records](hosted.json) on Intel(R) Xeon(R) 6975P-C

| Case | Stock | Repeat | NumPy | Scoped | Stock / scoped | NumPy / scoped | Stock / repeat | vs stock | vs NumPy |
|---|---:|---:|---:|---:|---|---|---|---|---|
| single | 69.348 | 68.681 | 17.275 | 13.181 | 5.268× [5.214, 5.312] | 1.309× [1.297, 1.340] | 1.010× [1.002, 1.016] | Faster | Faster |
| medium | 99.159 | 97.185 | 27.484 | 30.401 | 3.262× [3.213, 3.276] | 0.907× [0.898, 0.912] | 1.015× [1.011, 1.023] | Faster | Slower |
| large | 540.584 | 540.847 | 201.779 | 308.640 | 1.748× [1.742, 1.754] | 0.652× [0.645, 0.656] | 0.999× [0.997, 1.006] | Faster | Slower |
| super | 8,192.699 | 8,175.757 | 4,298.524 | 5,447.596 | 1.497× [1.488, 1.514] | 0.801× [0.765, 0.815] | 1.004× [1.001, 1.008] | Faster | Slower |
