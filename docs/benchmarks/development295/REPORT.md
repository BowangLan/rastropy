# Predicting lens distances during sampling

Revision `b3aadca303b638c17ba8c1d6ed16c0055cea5c19`. Wall times in seconds are medians
of eight rounds on one logical CPU. Ratios are paired medians and
percentile 95% bootstrap intervals. Stock and control use the original
packages. Previous and current use the same release wheel. Current
adds the lens prediction scope to the previous five. See the [protocol](METHOD.md) for
timing boundaries and workloads.

## Complete operations

| Workload | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---|---|---|---|---|
| Three-lens notebook | 266.97263 | 265.73252 | 24.10072 | 17.84682 | 14.912× [14.806, 15.146] | 1.355× [1.339, 1.371] | 1.001× [0.996, 1.008] | Faster | Faster |
| J1206 · 67,570 samples | 0.42748 | 0.42484 | 0.09166 | 0.09000 | 4.783× [4.687, 4.817] | 1.029× [0.976, 1.037] | 0.999× [0.971, 1.027] | Faster | Inconclusive |
| RXJ1131 · 500,000 samples | 0.99826 | 0.99511 | 0.35737 | 0.35470 | 2.802× [2.755, 2.848] | 1.000× [0.975, 1.015] | 1.003× [0.992, 1.012] | Faster | Inconclusive |
| PG 1115 · 3,626,960 samples | 3.77330 | 3.75611 | 1.95701 | 1.95621 | 1.926× [1.909, 1.942] | 1.000× [0.996, 1.007] | 1.004× [0.995, 1.012] | Faster | Inconclusive |

## Sampling or grid computation

The notebook row covers its sampling cell. The three observed systems
include the KDE fit, cosmology construction, distances, 32 queries and
scope exit. File parsing is excluded. These times use the same visits.

| Workload | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---|---|---|---|---|
| Three-lens notebook | 266.80246 | 265.56216 | 23.91766 | 17.66621 | 15.056× [14.947, 15.291] | 1.359× [1.342, 1.375] | 1.001× [0.996, 1.008] | Faster | Faster |
| J1206 · 67,570 samples | 0.39313 | 0.39103 | 0.04509 | 0.04162 | 9.454× [9.267, 9.492] | 1.066× [1.016, 1.102] | 1.001× [0.971, 1.027] | Faster | Faster |
| RXJ1131 · 500,000 samples | 0.88275 | 0.87509 | 0.23093 | 0.22688 | 3.883× [3.776, 3.937] | 1.009× [0.972, 1.036] | 1.004× [0.990, 1.019] | Faster | Inconclusive |
| PG 1115 · 3,626,960 samples | 3.08763 | 3.07185 | 1.25953 | 1.25965 | 2.445× [2.430, 2.468] | 1.001× [0.996, 1.004] | 1.003× [0.994, 1.015] | Faster | Inconclusive |

## CPU time

Median process CPU seconds per complete operation. These measurements
help identify scheduling effects. The decisions above use elapsed time.

| Workload | Stock | Control | Previous | Current |
|---|---:|---:|---:|---:|
| Three-lens notebook | 266.91861 | 265.66908 | 24.09388 | 17.84529 |
| J1206 · 67,570 samples | 0.42747 | 0.42481 | 0.09166 | 0.09000 |
| RXJ1131 · 500,000 samples | 0.99811 | 0.99495 | 0.35726 | 0.35458 |
| PG 1115 · 3,626,960 samples | 3.77278 | 3.75408 | 1.95678 | 1.95600 |

## What would 100× require?

For each round, divide stock wall time by 100 and subtract the current
time outside the inner phase. In the notebook the outside time includes
simulation and plotting. In the scans it includes scope entry and file
parsing. The table gives medians in milliseconds and the number of
rounds that exceed the target even with a zero-cost inner phase.
This calculation holds the outside times fixed. It assumes no changes
in workload or overlap.

| Workload | Target total | Outside | Left for inner phase | Over budget / 8 |
|---|---:|---:|---:|---:|
| Three-lens notebook | 2669.73 | 181.03 | 2487.67 | 0 |
| J1206 · 67,570 samples | 4.27 | 47.79 | -43.52 | 8 |
| RXJ1131 · 500,000 samples | 9.98 | 128.28 | -118.28 | 8 |
| PG 1115 · 3,626,960 samples | 37.73 | 691.82 | -654.04 | 8 |

## Peak memory

Peak worker RSS in MiB including validation and the unscored audit.
The systems and hosts differ. Compare within each row.

| Workload | CPU | Stock | Control | Previous | Current |
|---|---|---:|---:|---:|---:|
| Three-lens notebook | AMD EPYC 7763 64-Core Processor | 340.9 | 340.9 | 338.5 | 338.4 |
| J1206 · 67,570 samples | INTEL(R) XEON(R) PLATINUM 8573C | 248.6 | 247.9 | 249.9 | 249.6 |
| RXJ1131 · 500,000 samples | Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz | 279.1 | 275.7 | 280.6 | 280.5 |
| PG 1115 · 3,626,960 samples | AMD EPYC 9V74 80-Core Processor | 492.8 | 490.0 | 502.9 | 502.6 |

## Independent numerical check

Largest absolute differences across 32 predictions versus [numerical
integration and an extended-precision density sum](science.py). The
first two columns check the saved job outputs. For the published
measurements, the remaining columns check a separate [replay](distances.py)
that matches the stock prediction trace byte for byte. These checks use
the same 100-interval interpolation scheme. All accelerated observations
also had to agree exactly with stock within each job.

| Lens | H0 | Log density | Delay distance (Mpc) | Deflector distance (Mpc) | Modulus (mag) |
|---|---:|---:|---:|---:|---:|
| J1206 · 67,570 samples | 0 | 3.1974e-14 | 5.457e-12 | 6.8212e-13 | 5.3291e-15 |
| RXJ1131 · 500,000 samples | 0 | 1.4033e-13 | 9.0949e-13 | 2.2737e-13 | 3.5527e-15 |
| PG 1115 · 3,626,960 samples | 0 | 3.979e-13 | 9.0949e-13 | 3.4106e-13 | 4.4409e-15 |

## Effect of interpolation and CPU profile in the archived scans

Maxima over the same 32 Hubble constants. Distance ratios compare the
local interpolated distances and direct Astropy values. The log-density
difference compares two independent checks using the gridded and
[ungridded](../development289/science.py) models. The last columns
compare logarithms and modulus values on one runner with two NumPy
dispatch settings. See the [parity discussion](PROOF.md).

| Lens | Delay | Deflector | Δ log density | Logs / 64 | Moduli / 32 | Max Δ (mag) |
|---|---:|---:|---:|---:|---:|---:|
| J1206 · 67,570 samples | 0.00681% | 0.00402% | 0.00231435 | 3 | 3 | 3.5527e-15 |
| RXJ1131 · 500,000 samples | 0.01635% | 0.01094% | 0.00792328 | 5 | 5 | 3.5527e-15 |
| PG 1115 · 3,626,960 samples | 0.02281% | 0.01736% | 0.00833659 | 4 | 4 | 3.5527e-15 |
