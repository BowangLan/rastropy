# H.E.S.S. Crab spectral analysis

[Six paired rounds](https://github.com/BowangLan/rastropy/actions/runs/49919372032) cover four public observations and two sets of energy bins. Each time is the median in seconds. Each ratio is the median of within-host ratios with a paired 95% bootstrap interval.

## Elapsed time

| Work | Stock | Repeat | Scoped | Stock / scoped | Stock / repeat | Decision |
|---|---:|---:|---:|---:|---:|---|
| All 107 statements | 108.359 | 109.826 | 43.350 | 2.492× [2.455, 2.512] | 0.998× [0.987, 1.003] | Faster |
| Both flux estimates | 99.917 | 101.316 | 34.659 | 2.876× [2.815, 2.900] | 0.998× [0.987, 1.003] | Faster |
| Original energy bins | 63.242 | 64.132 | 20.846 | 3.027× [2.942, 3.051] | 0.996× [0.986, 1.003] | Faster |
| Regrouped energy bins | 36.676 | 37.184 | 13.813 | 2.648× [2.619, 2.675] | 0.999× [0.987, 1.005] | Faster |
| Remaining work | 8.442 | 8.510 | 8.691 | 0.977× [0.969, 0.980] | 1.000× [0.992, 1.003] | Inconclusive |

## Process CPU time

| Work | Stock | Repeat | Scoped | Stock / scoped | Stock / repeat | Decision |
|---|---:|---:|---:|---:|---:|---|
| All 107 statements | 108.338 | 109.775 | 43.337 | 2.492× [2.456, 2.512] | 0.998× [0.987, 1.003] | Faster |
| Both flux estimates | 99.897 | 101.295 | 34.652 | 2.876× [2.816, 2.901] | 0.998× [0.987, 1.003] | Faster |
| Original energy bins | 63.227 | 64.117 | 20.840 | 3.027× [2.943, 3.051] | 0.996× [0.986, 1.003] | Faster |
| Regrouped energy bins | 36.670 | 37.178 | 13.811 | 2.648× [2.620, 2.676] | 0.999× [0.987, 1.005] | Faster |
| Remaining work | 8.440 | 8.480 | 8.685 | 0.977× [0.969, 0.980] | 1.000× [0.996, 1.003] | Inconclusive |

## Individual elapsed times and peak memory

A denotes stock, B a stock repeat and C the sensitivity scope. Peak RSS in MiB includes imports, observations and rendering. Warm-up records remain in the files.

| Slot | Order | A | B | C | A / C | Peak MiB A / B / C |
|---|---|---:|---:|---:|---:|---:|
| [0](first/slot0.json) | ABC | 122.374 | 122.917 | 49.828 |  2.456× | 281.3 / 281.3 / 288.0 |
| [1](first/slot1.json) | BCA | 87.792 | 87.739 | 34.811 |  2.522× | 279.7 / 279.6 / 286.9 |
| [2](first/slot2.json) | CAB | 142.866 | 142.199 | 58.216 |  2.454× | 282.5 / 282.5 / 289.4 |
| [3](first/slot3.json) | CBA | 117.911 | 119.960 | 47.216 |  2.497× | 282.0 / 282.0 / 289.5 |
| [4](first/slot4.json) | ACB | 88.531 | 88.432 | 35.610 |  2.486× | 284.7 / 284.5 / 291.8 |
| [5](first/slot5.json) | BAC | 98.808 | 99.692 | 39.484 |  2.502× | 281.8 / 282.1 / 289.1 |

The elapsed total includes scope entry and exit. Both estimates include fitting and other statistics. Remaining work includes the data products, joint and stacked fits and plotting. The two timing clocks and overlapping rows describe a single workflow. See the [method](METHOD.md), [parity argument](PROOF.md) and [interpretation](README.md).

## Local packed prediction diagnostic

[Batch timings](first/scaling.json) use repeated values from four observed spectra. The baseline is vectorized NumPy. Each value is the median of 12 batch means in microseconds per call. See the [size protocol](SCALING.md).

| Bins | NumPy | Repeat | Rust | NumPy / Rust | NumPy / repeat | Decision |
|---:|---:|---:|---:|---:|---:|---|
| 1,024 | 16.05 | 15.29 | 7.83 | 2.035× [1.841, 2.251] | 0.964× [0.869, 1.121] | Unstable control |
| 16,384 | 38.75 | 39.44 | 102.98 | 0.367× [0.341, 0.396] | 0.984× [0.918, 1.018] | Unstable control |
| 1,048,576 | 5281.32 | 5588.42 | 9021.88 | 0.586× [0.567, 0.623] | 0.978× [0.877, 0.995] | Unstable control |
