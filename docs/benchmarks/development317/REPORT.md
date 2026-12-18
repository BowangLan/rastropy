# H.E.S.S. Crab tutorial and normalization scans

[Measured source](https://github.com/BowangLan/rastropy/tree/b3e47bdc2253138b7575db085da42dc54d417de7) ·
[Eight runner jobs](https://github.com/BowangLan/rastropy/actions/runs/50228888655) ·
[Protocol](METHOD.md) · [Observer limits](PROOF.md)

Both stock configurations run without Rastropy. Prior uses the sensitivity and
covariance scopes. Rastropy adds the WStat fit scope on the same wheel.
Times are medians. Ratios use the median
of within-runner ratios with paired 95% bootstrap intervals. Hosts vary.

## Elapsed seconds

| Case | Stock | Repeat | Prior | Rastropy | Stock / Rastropy | Prior / Rastropy | Stock / repeat | vs stock | vs Prior |
|---|---:|---:|---:|---:|---|---|---|---|---|
| Full tutorial | 108.398 | 108.378 | 33.736 | 20.772 | 5.201× [5.101, 5.294] | 1.619× [1.562, 1.625] | 1.003× [1.000, 1.013] | Faster | Faster |
| Both flux estimates | 99.994 | 99.984 | 26.280 | 13.295 | 7.500× [7.326, 7.695] | 1.964× [1.904, 1.980] | 1.002× [0.989, 1.013] | Faster | Faster |
| Other statements and scope | 8.404 | 8.372 | 7.456 | 7.477 | 1.126× [1.115, 1.139] | 0.997× [0.952, 1.001] | 1.009× [1.004, 1.012] | Faster | Inconclusive |

## Process CPU seconds

| Case | Stock | Repeat | Prior | Rastropy | Stock / Rastropy | Prior / Rastropy | Stock / repeat | vs stock | vs Prior |
|---|---:|---:|---:|---:|---|---|---|---|---|
| Full tutorial | 108.379 | 108.352 | 33.726 | 20.764 | 5.201× [5.102, 5.293] | 1.618× [1.562, 1.626] | 1.003× [1.000, 1.013] | Faster | Faster |
| Both flux estimates | 99.982 | 99.960 | 26.273 | 13.289 | 7.499× [7.325, 7.694] | 1.963× [1.903, 1.981] | 1.002× [0.989, 1.013] | Faster | Faster |
| Other statements and scope | 8.398 | 8.370 | 7.453 | 7.475 | 1.126× [1.115, 1.138] | 0.997× [0.951, 1.002] | 1.008× [1.004, 1.012] | Faster | Inconclusive |

## Individual timed visits

Full elapsed seconds and peak RSS in MiB. Each link includes the warmup
and all timed records from one job. Peak memory covers the entire process.

| Job | CPU | Stock | Repeat | Prior | Rastropy | Peak RSS (same order) | WStat Rust | WStat stock |
|---|---|---:|---:|---:|---:|---|---:|---:|
| [0](slot0.json) | AMD EPYC 9V45 96-Core Processor | 71.527 | 70.597 | 21.395 | 13.512 | 284.5 / 284.5 / 293.4 / 293.2 | 21,940 | 936 |
| [1](slot1.json) | AMD EPYC 9V74 80-Core Processor | 96.900 | 98.436 | 30.023 | 18.545 | 284.7 / 284.8 / 293.4 / 293.3 | 21,940 | 936 |
| [2](slot2.json) | Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz | 129.085 | 128.142 | 40.519 | 25.039 | 284.7 / 284.8 / 293.2 / 293.4 | 21,940 | 936 |
| [3](slot3.json) | AMD EPYC 9V74 80-Core Processor | 97.334 | 97.263 | 30.095 | 18.165 | 284.6 / 284.7 / 293.3 / 293.3 | 21,940 | 936 |
| [4](slot4.json) | INTEL(R) XEON(R) PLATINUM 8573C | 120.383 | 118.320 | 37.378 | 22.998 | 284.5 / 284.4 / 293.4 / 293.3 | 21,940 | 936 |
| [5](slot5.json) | AMD EPYC 9V45 96-Core Processor | 68.097 | 68.073 | 20.649 | 13.848 | 284.7 / 284.6 / 293.3 / 293.2 | 21,940 | 936 |
| [6](slot6.json) | INTEL(R) XEON(R) PLATINUM 8573C | 119.462 | 119.431 | 37.438 | 23.075 | 284.5 / 284.5 / 293.3 / 293.1 | 21,940 | 936 |
| [7](slot7.json) | AMD EPYC 7763 64-Core Processor | 144.590 | 143.929 | 44.279 | 28.344 | 284.5 / 284.1 / 291.8 / 292.2 | 22,636 | 928 |

## Time per complete scan in milliseconds

[Construction](SCALING.md) · [All records](hosted.json) ·
[Runner](https://github.com/BowangLan/rastropy/actions/runs/50229507453)

Twelve paired rounds on one AMD EPYC 7763 64-Core Processor. Each scan uses 12 normalizations.
Stock, repeat and Rastropy run `Fit.stat_profile`. Only the fit scope
is active. Direct calls Gammapy's `wstat` on ready arrays, omitting the
model, parameter and cache updates. Only the first six bins are observed.
Larger arrays cycle those values. These tests add no project votes.

| Case | Stock | Repeat | Direct | Rastropy | Stock / Rastropy | Direct / Rastropy | Stock / repeat | vs stock | vs Direct |
|---|---:|---:|---:|---:|---|---|---|---|---|
| 6 bins | 10.169 | 10.325 | 1.044 | 4.101 | 2.485× [2.447, 2.509] | 0.251× [0.243, 0.255] | 0.990× [0.982, 0.997] | Faster | Slower |
| 8,192 bins | 15.394 | 15.468 | 5.682 | 6.687 | 2.305× [2.288, 2.326] | 0.853× [0.840, 0.857] | 0.997× [0.987, 1.004] | Faster | Slower |
| 131,072 bins | 136.584 | 136.104 | 100.071 | 50.143 | 2.604× [2.510, 2.766] | 2.007× [1.932, 2.031] | 1.007× [0.998, 1.014] | Faster | Faster |
| 1,048,576 bins | 920.161 | 974.565 | 787.141 | 399.409 | 2.321× [2.282, 2.538] | 1.951× [1.908, 2.029] | 0.996× [0.949, 1.018] | Unstable control | Unstable control |
