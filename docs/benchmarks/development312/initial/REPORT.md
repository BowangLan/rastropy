# Gaussian profiles and nonlinear fits on observed spectra

[Measured code](https://github.com/BowangLan/rastropy/tree/f224e23168f182c4a72ea8a1e2b8f8c526bb058c) ·
[Hosted measurements](https://github.com/BowangLan/rastropy/actions/runs/50203358860) ·
[Protocol](../METHOD.md) · [Parity checks](../PROOF.md)

Each row uses 12 paired rounds on one logical CPU. Times are medians
in milliseconds per operation. The two ratios use within-round wall
times and 95% bootstrap intervals. A repeat interval extending beyond
0.95–1.05 invalidates both speed and slowdown claims on that row.
The primary outcome is one complete set of window fits. Prepared
operations are separate measurements.

## Fit all windows

| Samples | Astropy ms | Rastropy ms | Astropy / Rastropy | Astropy / repeat | Verdict |
|---|---:|---:|---|---|---|
| [32,768](medium.json) | 35.743 | 31.686 | 1.125× [1.106, 1.145] | 1.002× [0.993, 1.017] | Faster |
| [262,144](large.json) | 250.749 | 216.805 | 1.154× [1.151, 1.161] | 1.000× [0.991, 1.005] | Faster |
| [4,057,462](super.json) | 3,007.701 | 2,893.857 | 1.040× [1.037, 1.043] | 1.000× [0.990, 1.005] | Inconclusive |

## Line profile

| Samples | Astropy ms | Rastropy ms | Astropy / Rastropy | Astropy / repeat | Verdict |
|---|---:|---:|---|---|---|
| [32,768](medium.json) | 0.231 | 0.055 | 4.207× [4.151, 4.246] | 0.998× [0.990, 1.004] | Faster |
| [262,144](large.json) | 3.797 | 0.301 | 12.617× [12.469, 12.846] | 1.001× [0.998, 1.005] | Faster |
| [4,057,462](super.json) | 31.962 | 2.102 | 15.160× [14.627, 15.775] | 0.998× [0.989, 1.007] | Faster |

## Three derivatives

| Samples | Astropy ms | Rastropy ms | Astropy / Rastropy | Astropy / repeat | Verdict |
|---|---:|---:|---|---|---|
| [32,768](medium.json) | 0.279 | 0.050 | 5.552× [5.532, 5.581] | 0.995× [0.983, 0.998] | Faster |
| [262,144](large.json) | 7.149 | 0.509 | 14.036× [13.457, 14.238] | 0.998× [0.993, 1.018] | Faster |
| [4,057,462](super.json) | 49.591 | 5.250 | 9.412× [9.203, 9.493] | 0.998× [0.990, 1.011] | Faster |

## Broad profile

| Samples | Astropy ms | Rastropy ms | Astropy / Rastropy | Astropy / repeat | Verdict |
|---|---:|---:|---|---|---|
| [32,768](medium.json) | 0.084 | 0.093 | 0.906× [0.902, 0.919] | 0.989× [0.988, 0.999] | Slower |
| [262,144](large.json) | 1.681 | 1.633 | 1.029× [1.022, 1.036] | 1.002× [0.995, 1.009] | Inconclusive |
| [4,057,462](super.json) | 11.911 | 9.804 | 1.211× [1.192, 1.245] | 1.029× [0.988, 1.040] | Faster |

## Solver behavior and resources

Solved counts converged fits out of all windows. All windows remain in
the elapsed times and output checks, including failures to converge.
The native call counts come from unscored validation. Peak RSS in MiB
covers each worker's full lifetime across all four tasks and checks.
The CPU columns give median process CPU milliseconds for the fit survey.

| Rows | Solved | Warnings | Profiles | Derivatives | Stock CPU | New CPU | Stock RSS | New RSS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 32,768 | 4/4 | 0 | 71 | 63 | 35.74 | 31.68 | 254.3 | 254.3 |
| 262,144 | 32/32 | 0 | 358 | 294 | 250.64 | 216.80 | 254.3 | 254.3 |
| 4,057,462 | 493/495 | 2 | 6,695 | 5,705 | 3,006.98 | 2,893.22 | 429.6 | 389.3 |

Each input size ran on its own host.

* 32,768 samples on AMD EPYC 9V74 80-Core Processor
* 262,144 samples on AMD EPYC 7763 64-Core Processor
* 4,057,462 samples on AMD EPYC 9V74 80-Core Processor
