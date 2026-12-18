# SunPy reprojection and Astropy coordinate methods

[Protocol](METHOD.md) · [Parity and scope](PROOF.md)

Each column uses eight measured rounds on one CPU after an unscored preflight.
Only the gallery runs the complete public example. Each additional group times
a sequence of four public methods on a prepared grid and each method within it.
The sequence includes scope entry and exit. Every stage shares its sequence's
memory reading. A failed stock repeat check withholds both speed judgments for
its row. Treat raw ratios on those rows as diagnostics.

[Measured source](https://github.com/BowangLan/rastropy/tree/ea177b864c163778e72b8c7640292f7f79ff7474) ·
[Public run](https://github.com/BowangLan/rastropy/actions/runs/50285581939) ·
[Raw timings](measurements.json)

INTEL(R) XEON(R) PLATINUM 8573C, one logical CPU. Wall times are medians in milliseconds.
Intervals are 95% bootstrap intervals for the median paired wall-time ratio.

| Work | Stock | Repeat | Previous | Current | Stock / current | Previous / current |
|---|---:|---:|---:|---:|---:|---:|
| SunPy gallery | 8,278.762 | 8,242.410 | 5,357.147 | 5,241.542 | 1.583× [1.567, 1.600] | 1.014× [1.011, 1.023] |
| 1,048,576 · all four calls | 166.500 | 164.989 | 59.147 | 51.091 | 3.259× [3.159, 3.358] | 1.164× [1.151, 1.192] |
| 1,048,576 · transform | 8.008 | 7.882 | 6.821 | 5.837 | 1.373× [1.118, 1.571] | 1.168× [1.143, 1.179] |
| 1,048,576 · norm | 3.794 | 3.686 | 3.427 | 3.393 | 1.134× [1.026, 1.230] | 1.001× [0.978, 1.032] |
| 1,048,576 · from_cartesian | 137.368 | 137.603 | 30.887 | 26.958 | 5.102× [5.012, 5.188] | 1.146× [1.129, 1.180] |
| 1,048,576 · to_cartesian | 17.027 | 16.746 | 17.968 | 14.587 | 1.181× [1.140, 1.214] | 1.224× [1.205, 1.249] |
| 4,194,304 · all four calls | 665.864 | 664.796 | 239.982 | 206.441 | 3.238× [3.201, 3.350] | 1.161× [1.158, 1.172] |
| 4,194,304 · transform | 33.858 | 33.671 | 33.631 | 30.613 | 1.105× [1.084, 1.123] | 1.106× [1.093, 1.113] |
| 4,194,304 · norm | 16.769 | 16.401 | 16.958 | 16.779 | 1.013× [0.982, 1.036] | 1.015× [0.989, 1.044] |
| 4,194,304 · from_cartesian | 545.259 | 544.429 | 117.936 | 101.460 | 5.400× [5.356, 5.578] | 1.167× [1.152, 1.173] |
| 4,194,304 · to_cartesian | 70.179 | 69.978 | 70.629 | 57.498 | 1.218× [1.216, 1.220] | 1.229× [1.219, 1.266] |
| 16,777,216 · all four calls | 2,661.166 | 2,656.589 | 949.716 | 815.485 | 3.266× [3.247, 3.281] | 1.166× [1.161, 1.171] |
| 16,777,216 · transform | 135.061 | 134.806 | 134.389 | 121.622 | 1.111× [1.087, 1.123] | 1.102× [1.093, 1.119] |
| 16,777,216 · norm | 65.991 | 65.860 | 66.688 | 65.855 | 1.004× [1.002, 1.007] | 1.007× [1.001, 1.018] |
| 16,777,216 · from_cartesian | 2,180.635 | 2,173.495 | 464.857 | 396.404 | 5.500× [5.476, 5.563] | 1.174× [1.169, 1.195] |
| 16,777,216 · to_cartesian | 279.910 | 280.084 | 282.192 | 231.178 | 1.210× [1.204, 1.221] | 1.223× [1.219, 1.231] |

| Work | Stock / repeat | Against stock | Against previous |
|---|---|---|---|
| SunPy gallery | 1.013× [0.997, 1.026] | Faster | Inconclusive |
| 1,048,576 · all four calls | 1.007× [0.998, 1.020] | Faster | Faster |
| 1,048,576 · transform | 1.014× [0.997, 1.068] | Unstable control | Unstable control |
| 1,048,576 · norm | 1.054× [0.969, 1.113] | Unstable control | Unstable control |
| 1,048,576 · from_cartesian | 1.001× [0.996, 1.003] | Faster | Faster |
| 1,048,576 · to_cartesian | 1.020× [0.995, 1.042] | Faster | Faster |
| 4,194,304 · all four calls | 1.004× [0.999, 1.029] | Faster | Faster |
| 4,194,304 · transform | 1.003× [0.989, 1.023] | Faster | Faster |
| 4,194,304 · norm | 1.031× [0.999, 1.047] | Inconclusive | Inconclusive |
| 4,194,304 · from_cartesian | 1.003× [0.999, 1.023] | Faster | Faster |
| 4,194,304 · to_cartesian | 1.006× [0.992, 1.012] | Faster | Faster |
| 16,777,216 · all four calls | 1.002× [0.995, 1.006] | Faster | Faster |
| 16,777,216 · transform | 0.998× [0.985, 1.017] | Faster | Faster |
| 16,777,216 · norm | 1.000× [0.991, 1.006] | Inconclusive | Inconclusive |
| 16,777,216 · from_cartesian | 1.003× [1.000, 1.006] | Faster | Faster |
| 16,777,216 · to_cartesian | 1.000× [0.986, 1.015] | Faster | Faster |

Each cell below gives median CPU milliseconds and peak worker RSS in MiB.
Peaks include setup, earlier operations and the preflight.

| Work | Stock | Repeat | Previous | Current |
|---|---:|---:|---:|---:|
| SunPy gallery | 8,276.60 / 694.5 | 8,238.60 / 695.4 | 5,354.75 / 657.3 | 5,239.79 / 657.3 |
| 1,048,576 · all four calls | 166.47 / 694.5 | 164.76 / 695.4 | 59.14 / 657.3 | 51.07 / 657.3 |
| 1,048,576 · transform | 8.01 / 694.5 | 7.88 / 695.4 | 6.82 / 657.3 | 5.84 / 657.3 |
| 1,048,576 · norm | 3.79 / 694.5 | 3.69 / 695.4 | 3.43 / 657.3 | 3.39 / 657.3 |
| 1,048,576 · from_cartesian | 137.35 / 694.5 | 137.23 / 695.4 | 30.89 / 657.3 | 26.95 / 657.3 |
| 1,048,576 · to_cartesian | 17.03 / 694.5 | 16.75 / 695.4 | 17.97 / 657.3 | 14.58 / 657.3 |
| 4,194,304 · all four calls | 665.80 / 694.5 | 664.75 / 695.4 | 239.97 / 662.1 | 206.41 / 657.3 |
| 4,194,304 · transform | 33.78 / 694.5 | 33.67 / 695.4 | 33.63 / 662.1 | 30.62 / 657.3 |
| 4,194,304 · norm | 16.76 / 694.5 | 16.40 / 695.4 | 16.95 / 662.1 | 16.78 / 657.3 |
| 4,194,304 · from_cartesian | 545.23 / 694.5 | 544.40 / 695.4 | 117.93 / 662.1 | 101.46 / 657.3 |
| 4,194,304 · to_cartesian | 70.17 / 694.5 | 69.96 / 695.4 | 70.62 / 662.1 | 57.48 / 657.3 |
| 16,777,216 · all four calls | 2,660.98 / 1,987.9 | 2,656.35 / 1,964.6 | 949.64 / 1,974.1 | 815.43 / 1,906.2 |
| 16,777,216 · transform | 134.38 / 1,987.9 | 134.81 / 1,964.6 | 134.39 / 1,974.1 | 121.62 / 1,906.2 |
| 16,777,216 · norm | 65.97 / 1,987.9 | 65.84 / 1,964.6 | 66.68 / 1,974.1 | 65.85 / 1,906.2 |
| 16,777,216 · from_cartesian | 2,179.80 / 1,987.9 | 2,173.34 / 1,964.6 | 464.81 / 1,974.1 | 396.40 / 1,906.2 |
| 16,777,216 · to_cartesian | 279.88 / 1,987.9 | 280.07 / 1,964.6 | 282.14 / 1,974.1 | 231.15 / 1,906.2 |
