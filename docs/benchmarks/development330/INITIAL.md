# Initial trial with packed norms in Rust

[Protocol](METHOD.md) · [Parity and scope](PROOF.md)

Each column uses eight measured rounds on one CPU after an unscored preflight.
Only the gallery runs the complete public example. Each additional group times
a sequence of four public methods on a prepared grid and each method within it.
The sequence includes scope entry and exit. Every stage shares its sequence's
memory reading. A failed stock repeat check withholds both speed judgments for
its row. Treat raw ratios on those rows as diagnostics.

[Measured source](https://github.com/BowangLan/rastropy/tree/027fd58f08925d8ae367816b49360a0600accfb5) ·
[Public run](https://github.com/BowangLan/rastropy/actions/runs/50283549415) ·
[Raw timings](initial.json)

Intel(R) Xeon(R) 6975P-C, one logical CPU. Wall times are medians in milliseconds.
Intervals are 95% bootstrap intervals for the median paired wall-time ratio.

| Work | Stock | Repeat | Previous | Current | Stock / current | Previous / current |
|---|---:|---:|---:|---:|---:|---:|
| SunPy gallery | 6,266.000 | 6,255.072 | 4,211.644 | 4,173.747 | 1.497× [1.488, 1.522] | 1.008× [1.000, 1.024] |
| 1,048,576 · all four calls | 135.679 | 129.927 | 47.853 | 47.472 | 2.849× [2.734, 2.875] | 1.001× [0.907, 1.045] |
| 1,048,576 · transform | 11.102 | 5.386 | 4.530 | 4.389 | 2.024× [1.100, 2.796] | 1.055× [0.842, 1.375] |
| 1,048,576 · norm | 3.398 | 1.924 | 1.884 | 6.633 | 0.502× [0.386, 0.556] | 0.285× [0.264, 0.346] |
| 1,048,576 · from_cartesian | 108.776 | 109.250 | 26.008 | 24.046 | 4.541× [4.420, 4.690] | 1.100× [1.050, 1.159] |
| 1,048,576 · to_cartesian | 12.813 | 12.950 | 14.267 | 11.795 | 1.099× [1.060, 1.109] | 1.209× [1.169, 1.247] |
| 4,194,304 · all four calls | 545.894 | 544.317 | 212.891 | 201.693 | 2.704× [2.613, 2.759] | 1.064× [1.011, 1.076] |
| 4,194,304 · transform | 43.040 | 43.482 | 40.918 | 40.668 | 1.065× [0.950, 1.195] | 1.071× [0.937, 1.138] |
| 4,194,304 · norm | 12.486 | 12.232 | 12.638 | 25.211 | 0.496× [0.440, 0.524] | 0.489× [0.427, 0.503] |
| 4,194,304 · from_cartesian | 433.219 | 433.240 | 100.971 | 89.212 | 4.864× [4.765, 4.914] | 1.135× [1.122, 1.147] |
| 4,194,304 · to_cartesian | 55.816 | 55.907 | 57.345 | 46.811 | 1.191× [1.189, 1.195] | 1.227× [1.217, 1.231] |
| 16,777,216 · all four calls | 2,169.281 | 2,166.790 | 845.875 | 830.518 | 2.603× [2.550, 2.672] | 1.034× [0.981, 1.042] |
| 16,777,216 · transform | 175.171 | 173.748 | 164.707 | 161.472 | 1.104× [0.952, 1.205] | 1.095× [0.924, 1.122] |
| 16,777,216 · norm | 41.402 | 41.587 | 41.445 | 122.919 | 0.335× [0.307, 0.362] | 0.335× [0.306, 0.352] |
| 16,777,216 · from_cartesian | 1,727.056 | 1,726.210 | 408.819 | 358.771 | 4.812× [4.775, 4.934] | 1.138× [1.119, 1.159] |
| 16,777,216 · to_cartesian | 226.624 | 226.489 | 229.868 | 188.937 | 1.200× [1.190, 1.205] | 1.217× [1.214, 1.222] |

| Work | Stock / repeat | Against stock | Against previous |
|---|---|---|---|
| SunPy gallery | 1.001× [0.988, 1.012] | Faster | Inconclusive |
| 1,048,576 · all four calls | 1.027× [0.996, 1.058] | Unstable control | Unstable control |
| 1,048,576 · transform | 1.502× [0.932, 2.547] | Unstable control | Unstable control |
| 1,048,576 · norm | 1.547× [1.019, 1.998] | Unstable control | Unstable control |
| 1,048,576 · from_cartesian | 1.000× [0.989, 1.007] | Faster | Faster |
| 1,048,576 · to_cartesian | 0.994× [0.971, 1.002] | Faster | Faster |
| 4,194,304 · all four calls | 1.002× [0.990, 1.007] | Faster | Faster |
| 4,194,304 · transform | 1.014× [0.941, 1.085] | Unstable control | Unstable control |
| 4,194,304 · norm | 1.038× [0.937, 1.066] | Unstable control | Unstable control |
| 4,194,304 · from_cartesian | 0.999× [0.995, 1.002] | Faster | Faster |
| 4,194,304 · to_cartesian | 1.000× [0.987, 1.007] | Faster | Faster |
| 16,777,216 · all four calls | 1.003× [0.994, 1.009] | Faster | Inconclusive |
| 16,777,216 · transform | 1.017× [0.975, 1.093] | Unstable control | Unstable control |
| 16,777,216 · norm | 1.002× [0.994, 1.008] | Slower | Slower |
| 16,777,216 · from_cartesian | 1.002× [0.995, 1.005] | Faster | Faster |
| 16,777,216 · to_cartesian | 1.001× [0.996, 1.004] | Faster | Faster |

Each cell below gives median CPU milliseconds and peak worker RSS in MiB.
Peaks include setup, earlier operations and the preflight.

| Work | Stock | Repeat | Previous | Current |
|---|---:|---:|---:|---:|
| SunPy gallery | 6,264.13 / 695.4 | 6,252.21 / 695.0 | 4,210.98 / 657.6 | 4,172.53 / 657.5 |
| 1,048,576 · all four calls | 135.67 / 695.4 | 129.91 / 695.0 | 47.85 / 657.6 | 47.47 / 657.5 |
| 1,048,576 · transform | 11.10 / 695.4 | 5.39 / 695.0 | 4.53 / 657.6 | 4.39 / 657.5 |
| 1,048,576 · norm | 3.40 / 695.4 | 1.92 / 695.0 | 1.88 / 657.6 | 6.63 / 657.5 |
| 1,048,576 · from_cartesian | 108.78 / 695.4 | 109.24 / 695.0 | 26.00 / 657.6 | 24.04 / 657.5 |
| 1,048,576 · to_cartesian | 12.81 / 695.4 | 12.95 / 695.0 | 14.27 / 657.6 | 11.79 / 657.5 |
| 4,194,304 · all four calls | 545.84 / 695.4 | 544.29 / 695.0 | 212.76 / 662.1 | 201.67 / 657.5 |
| 4,194,304 · transform | 43.04 / 695.4 | 43.48 / 695.0 | 40.91 / 662.1 | 40.67 / 657.5 |
| 4,194,304 · norm | 12.49 / 695.4 | 12.23 / 695.0 | 12.64 / 662.1 | 25.21 / 657.5 |
| 4,194,304 · from_cartesian | 433.18 / 695.4 | 433.22 / 695.0 | 100.96 / 662.1 | 89.21 / 657.5 |
| 4,194,304 · to_cartesian | 55.82 / 695.4 | 55.91 / 695.0 | 57.34 / 662.1 | 46.81 / 657.5 |
| 16,777,216 · all four calls | 2,169.14 / 1,919.5 | 2,166.64 / 1,924.3 | 845.82 / 1,974.1 | 830.44 / 1,906.1 |
| 16,777,216 · transform | 175.17 / 1,919.5 | 173.72 / 1,924.3 | 164.70 / 1,974.1 | 161.47 / 1,906.1 |
| 16,777,216 · norm | 41.40 / 1,919.5 | 41.58 / 1,924.3 | 41.43 / 1,974.1 | 122.89 / 1,906.1 |
| 16,777,216 · from_cartesian | 1,726.88 / 1,919.5 | 1,726.11 / 1,924.3 | 408.80 / 1,974.1 | 358.74 / 1,906.1 |
| 16,777,216 · to_cartesian | 226.60 / 1,919.5 | 226.47 / 1,924.3 | 229.86 / 1,974.1 | 188.93 / 1,906.1 |
