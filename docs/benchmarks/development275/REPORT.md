# Measured cosmology workloads

Times are medians in seconds. Intervals resample paired rounds. The [protocol](METHOD.md) defines the control and decision thresholds.

## Three-lens notebook

6 measured rounds per method.

| Comparison | Baseline (s) | Candidate (s) | Ratio | 95% interval | Decision |
|---|---:|---:|---:|---:|---|
| Stock repeat | 659.897096 | 683.986721 | 0.965× | 0.881–1.280 | Inconclusive |
| Density only | 659.897096 | 211.111202 | 3.126× | 3.000–3.567 | Inconclusive |
| Both scopes | 659.897096 | 145.757250 | 4.527× | 3.588–5.692 | Inconclusive |
| Grid vs density only | 211.111202 | 145.757250 | 1.448× | 1.126–1.605 | Inconclusive |

## 1,024 quasars

12 measured rounds per method.

| Comparison | Baseline (s) | Candidate (s) | Ratio | 95% interval | Decision |
|---|---:|---:|---:|---:|---|
| Stock repeat | 0.020413 | 0.020388 | 1.001× | 0.972–1.030 | Stable |
| Astropy scope | 0.020413 | 0.002268 | 9.000× | 8.609–9.363 | Gain |
| Local class | 0.020413 | 0.002169 | 9.413× | 9.109–9.836 | Gain |

## 16,384 quasars

12 measured rounds per method.

| Comparison | Baseline (s) | Candidate (s) | Ratio | 95% interval | Decision |
|---|---:|---:|---:|---:|---|
| Stock repeat | 0.336274 | 0.340030 | 0.989× | 0.891–1.131 | Inconclusive |
| Astropy scope | 0.336274 | 0.028405 | 11.839× | 9.314–13.916 | Inconclusive |
| Local class | 0.336274 | 0.027901 | 12.052× | 11.058–13.930 | Inconclusive |

## 105,783 quasars

12 measured rounds per method.

| Comparison | Baseline (s) | Candidate (s) | Ratio | 95% interval | Decision |
|---|---:|---:|---:|---:|---|
| Stock repeat | 2.202289 | 2.260359 | 0.974× | 0.936–1.052 | Inconclusive |
| Astropy scope | 2.202289 | 0.135276 | 16.280× | 14.772–17.766 | Inconclusive |
| Local class | 2.202289 | 0.135768 | 16.221× | 14.543–17.993 | Inconclusive |

## Sensitivity to the interruption

The last round was interrupted. As a post hoc check, keeping just the first five complete rounds gives a stock repeat interval of 0.855–1.521×. The stock to both-scopes ratio is 4.591× (3.697–6.728×). The control decision is **inconclusive**. The primary analysis above retains all six rounds.

## Process measurements

Median phase and process CPU seconds for the notebook, with maximum peak RSS. Medians of separate phases need not sum to the median total.

| Method | Mock | Sampling | Plot | CPU | Peak MiB |
|---|---:|---:|---:|---:|---:|
| stock | 0.032 | 659.331 | 0.447 | 657.365 | 288.371 |
| repeat | 0.029 | 683.338 | 0.638 | 668.845 | 288.457 |
| density | 0.033 | 210.608 | 0.420 | 210.505 | 284.523 |
| grid | 0.044 | 145.147 | 0.503 | 145.510 | 284.598 |

The single SDSS process peaked at 121.31 MiB. All sizes share this process.

Measured revision `f7048d938d78933bcafd3c399ddb8f373d08d61b` on AMD EPYC Processor (with IBPB), Linux-6.8.0-147-generic-x86_64-with-glibc2.39, Python 3.12.16. Native extension SHA-256 `91530d48a80f2fcfb973c8ece19731c056152b20096637b973bde85c5126c5c1`.
