# One-CPU solar benchmark

[Protocol](METHOD.md) · [Parity and scope](PROOF.md)

Each build uses eight paired rounds following an unscored preflight.
Only the gallery measures the complete SunPy example. The other three
cases time Cartesian addition on prepared grids from that image.
A failed stock repeat check withholds both speed judgments for its row.
Treat the two campaigns independently.

## Expanded length range

[Measured source](https://github.com/BowangLan/rastropy/tree/0ebcedfeb619487ee1bc23b2b80f64d3bc411fc1) ·
[Public run](https://github.com/BowangLan/rastropy/actions/runs/50192080423) ·
[Raw timings](measurements.json)

Intel(R) Xeon(R) 6975P-C, one logical CPU. Wall times are medians in milliseconds.
Intervals are 95% bootstrap intervals for the median paired wall-time ratio.

| Work | Stock | Repeat | Previous | Current | Stock / current | Previous / current |
|---|---:|---:|---:|---:|---:|---:|
| SunPy gallery | 6,249.341 | 6,263.903 | 4,342.241 | 4,252.792 | 1.475× [1.463, 1.486] | 1.023× [0.984, 1.032] |
| 1,048,576 positions | 14.689 | 14.965 | 8.891 | 8.205 | 1.539× [1.279, 1.887] | 1.053× [0.948, 1.390] |
| 4,194,304 positions | 50.758 | 50.751 | 45.271 | 40.775 | 1.274× [1.217, 1.484] | 1.187× [1.080, 1.367] |
| 16,777,216 positions | 198.766 | 199.147 | 201.015 | 151.212 | 1.311× [1.263, 1.514] | 1.318× [1.286, 1.519] |

| Work | Stock / repeat | Against stock | Against previous |
|---|---|---|---|
| SunPy gallery | 1.000× [0.991, 1.010] | Faster | Inconclusive |
| 1,048,576 positions | 0.985× [0.696, 1.403] | Unstable control | Unstable control |
| 4,194,304 positions | 1.000× [0.981, 1.012] | Faster | Faster |
| 16,777,216 positions | 1.000× [0.996, 1.004] | Faster | Faster |

Each cell below gives median CPU milliseconds and peak worker RSS in MiB.
Peaks include setup, earlier operations and the preflight.

| Work | Stock | Repeat | Previous | Current |
|---|---:|---:|---:|---:|
| SunPy gallery | 6,246.09 / 695.9 | 6,261.13 / 695.5 | 4,341.60 / 679.4 | 4,249.76 / 658.5 |
| 1,048,576 positions | 14.69 / 695.9 | 14.97 / 695.5 | 8.90 / 679.4 | 8.21 / 658.5 |
| 4,194,304 positions | 50.76 / 695.9 | 50.69 / 695.5 | 45.28 / 679.4 | 40.78 / 658.5 |
| 16,777,216 positions | 198.75 / 1,451.7 | 199.14 / 1,452.1 | 199.78 / 1,458.8 | 151.22 / 1,074.4 |

## Initial build

[Measured source](https://github.com/BowangLan/rastropy/tree/9503e620b7763cbd8bce3d54945a0a08233d60fb) ·
[Public run](https://github.com/BowangLan/rastropy/actions/runs/50191306449) ·
[Raw timings](initial.json)

AMD EPYC 7763 64-Core Processor, one logical CPU. Wall times are medians in milliseconds.
Intervals are 95% bootstrap intervals for the median paired wall-time ratio.

| Work | Stock | Repeat | Previous | Current | Stock / current | Previous / current |
|---|---:|---:|---:|---:|---:|---:|
| SunPy gallery | 6,435.430 | 6,430.783 | 4,868.263 | 4,936.540 | 1.305× [1.278, 1.315] | 0.986× [0.969, 0.992] |
| 1,048,576 positions | 13.140 | 12.987 | 8.730 | 7.895 | 1.679× [1.288, 1.765] | 1.116× [0.994, 1.737] |
| 4,194,304 positions | 37.533 | 37.450 | 37.725 | 37.117 | 1.007× [0.836, 1.125] | 1.013× [0.856, 1.426] |
| 16,777,216 positions | 136.040 | 135.646 | 131.936 | 255.985 | 0.532× [0.523, 0.563] | 0.516× [0.511, 0.524] |

| Work | Stock / repeat | Against stock | Against previous |
|---|---|---|---|
| SunPy gallery | 0.997× [0.971, 1.019] | Faster | Inconclusive |
| 1,048,576 positions | 1.037× [0.933, 1.637] | Unstable control | Unstable control |
| 4,194,304 positions | 1.029× [0.923, 1.172] | Unstable control | Unstable control |
| 16,777,216 positions | 1.008× [0.779, 1.053] | Unstable control | Unstable control |

Each cell below gives median CPU milliseconds and peak worker RSS in MiB.
Peaks include setup, earlier operations and the preflight.

| Work | Stock | Repeat | Previous | Current |
|---|---:|---:|---:|---:|
| SunPy gallery | 6,426.11 / 694.7 | 6,424.18 / 694.7 | 4,863.74 / 679.1 | 4,929.62 / 657.0 |
| 1,048,576 positions | 13.15 / 694.7 | 12.99 / 694.7 | 8.74 / 679.1 | 7.90 / 657.0 |
| 4,194,304 positions | 37.52 / 694.7 | 37.46 / 694.7 | 37.73 / 679.1 | 37.11 / 657.0 |
| 16,777,216 positions | 136.03 / 1,420.4 | 135.15 / 1,452.0 | 131.94 / 1,458.5 | 255.98 / 1,030.0 |
