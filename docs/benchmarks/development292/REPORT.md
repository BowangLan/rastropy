# H.E.S.S. Crab spectral analysis

[Six paired rounds](https://github.com/BowangLan/rastropy/actions/runs/49923570284) cover four public observations and two sets of energy bins. Each time is the median in seconds. Each ratio is the median of within-host ratios with a paired 95% bootstrap interval.

## Elapsed time

| Work | Stock | Repeat | Scoped | Stock / scoped | Stock / repeat | Decision |
|---|---:|---:|---:|---:|---:|---|
| All 107 statements | 129.626 | 128.828 | 51.509 | 2.499× [2.423, 2.522] | 1.004× [0.994, 1.014] | Faster |
| Both flux estimates | 119.457 | 118.667 | 41.196 | 2.867× [2.788, 2.909] | 1.006× [0.994, 1.015] | Faster |
| Original energy bins | 75.578 | 75.215 | 24.773 | 3.005× [2.932, 3.058] | 1.005× [0.994, 1.016] | Faster |
| Regrouped energy bins | 43.879 | 43.453 | 16.422 | 2.656× [2.571, 2.684] | 1.004× [0.993, 1.016] | Faster |
| Remaining work | 10.170 | 10.160 | 10.313 | 0.975× [0.953, 0.992] | 0.995× [0.984, 1.009] | Inconclusive |

## Process CPU time

| Work | Stock | Repeat | Scoped | Stock / scoped | Stock / repeat | Decision |
|---|---:|---:|---:|---:|---:|---|
| All 107 statements | 129.592 | 128.799 | 51.496 | 2.499× [2.423, 2.522] | 1.004× [0.994, 1.014] | Faster |
| Both flux estimates | 119.424 | 118.640 | 41.188 | 2.866× [2.788, 2.909] | 1.006× [0.994, 1.015] | Faster |
| Original energy bins | 75.562 | 75.194 | 24.771 | 3.004× [2.933, 3.058] | 1.005× [0.994, 1.016] | Faster |
| Regrouped energy bins | 43.863 | 43.445 | 16.417 | 2.655× [2.570, 2.684] | 1.004× [0.993, 1.016] | Faster |
| Remaining work | 10.168 | 10.159 | 10.308 | 0.975× [0.953, 0.993] | 0.996× [0.985, 1.010] | Inconclusive |

## Individual elapsed times and peak memory

A denotes stock, B a stock repeat and C the sensitivity scope. Peak RSS in MiB includes imports, observations and rendering. Warm-up records remain in the files.

| Slot | Order | A | B | C | A / C | Peak MiB A / B / C |
|---|---|---:|---:|---:|---:|---:|
| [0](slot0.json) | ABC | 141.380 | 143.011 | 58.618 |  2.412× | 280.0 / 279.9 / 287.0 |
| [1](slot1.json) | BCA | 95.868 | 95.925 | 38.252 |  2.506× | 280.8 / 280.7 / 287.9 |
| [2](slot2.json) | CAB | 135.641 | 134.138 | 53.437 |  2.538× | 280.2 / 280.0 / 287.5 |
| [3](slot3.json) | CBA | 145.324 | 142.814 | 58.013 |  2.505× | 281.4 / 281.0 / 288.4 |
| [4](slot4.json) | ACB | 69.578 | 69.057 | 28.592 |  2.434× | 280.9 / 280.8 / 287.9 |
| [5](slot5.json) | BAC | 123.612 | 123.517 | 49.580 |  2.493× | 281.8 / 281.8 / 288.9 |

The elapsed total includes scope entry and exit. Both estimates include fitting and other statistics. Remaining work includes the data products, joint and stacked fits and plotting. The two timing clocks and overlapping rows describe a single workflow. See the [method](METHOD.md), [parity argument](PROOF.md) and [interpretation](README.md).

## Public packed prediction measurements

Microseconds per call, taking the median within each host before comparing six hosts. Each host runs the same vectorized NumPy control twice.

| Bins | NumPy | Repeat | Rust | NumPy / Rust | NumPy / repeat | Decision |
|---:|---:|---:|---:|---:|---:|---|
| 1,024 | 6.97 | 6.97 | 2.14 | 3.169× [3.016, 3.313] | 0.999× [0.996, 1.001] | Faster |
| 16,384 | 22.69 | 22.68 | 25.80 | 0.889× [0.775, 1.028] | 1.001× [0.998, 1.004] | Inconclusive |
| 1,048,576 | 1372.37 | 1364.65 | 1989.47 | 0.734× [0.688, 0.809] | 0.999× [0.991, 1.013] | Slower |

Records in order [0](batch0.json), [1](batch1.json), [2](batch2.json), [3](batch3.json), [4](batch4.json), [5](batch5.json)

## Local packed prediction diagnostic

[Batch timings](scaling.json) use repeated values from four observed spectra. The baseline is vectorized NumPy. Each value is the median of 12 batch means in microseconds per call. See the [size protocol](SCALING.md).

| Bins | NumPy | Repeat | Rust | NumPy / Rust | NumPy / repeat | Decision |
|---:|---:|---:|---:|---:|---:|---|
| 1,024 | 15.89 | 14.28 | 4.00 | 3.883× [3.653, 4.241] | 1.063× [0.965, 1.140] | Unstable control |
| 16,384 | 44.02 | 42.73 | 49.68 | 0.872× [0.801, 0.963] | 1.056× [0.959, 1.168] | Unstable control |
| 1,048,576 | 5840.14 | 5556.27 | 5872.37 | 0.977× [0.929, 1.004] | 1.044× [0.956, 1.129] | Unstable control |
