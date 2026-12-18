# Gaussian profiles and nonlinear fits on observed spectra

[Measured code](https://github.com/BowangLan/rastropy/tree/5170f5c4183bae4cb86036c290a264d4437658ec) ·
[Hosted measurements](https://github.com/BowangLan/rastropy/actions/runs/50204191621) ·
[Protocol](METHOD.md) · [Parity checks](PROOF.md)

Each row uses 12 paired rounds on one logical CPU. Times are medians
in milliseconds per operation. The two ratios use within-round wall
times and 95% bootstrap intervals. A repeat interval extending beyond
0.95–1.05 invalidates both speed and slowdown claims on that row.
The primary outcome is one complete set of window fits. Prepared
operations are separate measurements.

## Fit all windows

| Samples | Astropy ms | Rastropy ms | Astropy / Rastropy | Astropy / repeat | Verdict |
|---|---:|---:|---|---|---|
| [32,768](medium.json) | 35.171 | 31.292 | 1.122× [1.117, 1.129] | 1.005× [0.999, 1.009] | Faster |
| [262,144](large.json) | 242.672 | 222.225 | 1.093× [1.084, 1.099] | 1.001× [0.996, 1.007] | Faster |
| [4,057,462](super.json) | 4,489.153 | 4,202.859 | 1.067× [1.063, 1.071] | 0.999× [0.990, 1.005] | Faster |

## Line profile

| Samples | Astropy ms | Rastropy ms | Astropy / Rastropy | Astropy / repeat | Verdict |
|---|---:|---:|---|---|---|
| [32,768](medium.json) | 0.229 | 0.054 | 4.208× [4.187, 4.247] | 0.994× [0.991, 1.006] | Faster |
| [262,144](large.json) | 1.691 | 0.380 | 4.459× [4.414, 4.482] | 0.996× [0.984, 1.006] | Faster |
| [4,057,462](super.json) | 62.866 | 3.438 | 18.235× [17.732, 18.742] | 0.999× [0.987, 1.009] | Faster |

## Three derivatives

| Samples | Astropy ms | Rastropy ms | Astropy / Rastropy | Astropy / repeat | Verdict |
|---|---:|---:|---|---|---|
| [32,768](medium.json) | 0.279 | 0.050 | 5.535× [5.501, 5.574] | 0.996× [0.992, 1.008] | Faster |
| [262,144](large.json) | 4.554 | 0.729 | 6.267× [6.184, 6.287] | 1.004× [1.001, 1.012] | Faster |
| [4,057,462](super.json) | 84.364 | 7.535 | 11.198× [11.032, 11.254] | 1.003× [0.992, 1.014] | Faster |

## Broad profile

| Samples | Astropy ms | Rastropy ms | Astropy / Rastropy | Astropy / repeat | Verdict |
|---|---:|---:|---|---|---|
| [32,768](medium.json) | 0.084 | 0.082 | 1.023× [1.012, 1.033] | 0.985× [0.977, 0.993] | Inconclusive |
| [262,144](large.json) | 0.939 | 0.599 | 1.578× [1.563, 1.596] | 0.984× [0.969, 1.007] | Faster |
| [4,057,462](super.json) | 29.845 | 24.684 | 1.209× [1.203, 1.222] | 0.999× [0.986, 1.011] | Faster |

## Solver behavior and resources

Solved counts converged fits out of all windows. All windows remain in
the elapsed times and output checks, including failures to converge.
The native call counts come from unscored validation. Peak RSS in MiB
covers each worker's full lifetime across all four tasks and checks.
The CPU columns give median process CPU milliseconds for the fit survey.

| Rows | Solved | Warnings | Profiles | Derivatives | Stock CPU | New CPU | Stock RSS | New RSS |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 32,768 | 4/4 | 0 | 71 | 63 | 35.16 | 31.29 | 254.2 | 254.2 |
| 262,144 | 32/32 | 0 | 358 | 294 | 242.67 | 222.22 | 254.3 | 254.3 |
| 4,057,462 | 493/495 | 2 | 6,695 | 5,705 | 4,487.24 | 4,198.20 | 429.5 | 389.5 |

Each input size ran on its own host.

* 32,768 samples on AMD EPYC 9V74 80-Core Processor
* 262,144 samples on INTEL(R) XEON(R) PLATINUM 8573C
* 4,057,462 samples on AMD EPYC 7763 64-Core Processor
