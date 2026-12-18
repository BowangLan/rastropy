# H.E.S.S. spectra and flux fitting

[Measured revision](https://github.com/BowangLan/rastropy/tree/75f922386575ca3e62ef58d6c55b017632c772a9) ·
[Eight public jobs](https://github.com/BowangLan/rastropy/actions/runs/50293673700) ·
[Timing boundaries](METHOD.md) · [Correctness limits](PROOF.md)

Both stock arms run Gammapy with Astropy. Prior includes the batched sensitivity,
shared covariance and WStat scopes. Flux adds `flux_points=True`. The last two
rows each fit the same data three ways and draw a figure. Their sum is included
in the full tutorial. Times are medians. Ratios use within-host pairs with
95% bootstrap intervals. A noisy stock repeat disqualifies that comparison.

## Elapsed seconds

| Task | Stock | Repeat | Prior | Flux | Stock / flux | Prior / flux | Control | vs A | vs C |
|---|---:|---:|---:|---:|---|---|---|---|---|
| Full tutorial | 91.298 | 90.928 | 12.653 | 11.060 | 8.233× [8.033, 8.628] | 1.124× [1.120, 1.137] | 1.002× [0.990, 1.004] | Faster | Faster |
| Both comparisons | 2.219 | 2.212 | 2.222 | 0.754 | 2.807× [2.682, 3.004] | 2.766× [2.654, 3.018] | 1.001× [0.987, 1.007] | Faster | Faster |
| 27 bins | 1.188 | 1.177 | 1.177 | 0.390 | 2.857× [2.765, 3.094] | 2.807× [2.755, 3.110] | 1.001× [0.965, 1.014] | Faster | Faster |
| 14 bins | 1.032 | 1.035 | 1.045 | 0.364 | 2.769× [2.591, 2.867] | 2.723× [2.550, 2.918] | 1.006× [0.999, 1.009] | Faster | Faster |

## Process CPU seconds

| Task | Stock | Repeat | Prior | Flux | Stock / flux | Prior / flux | Control | vs A | vs C |
|---|---:|---:|---:|---:|---|---|---|---|---|
| Full tutorial | 91.292 | 90.919 | 12.652 | 11.059 | 8.233× [8.033, 8.638] | 1.125× [1.118, 1.137] | 1.002× [0.990, 1.004] | Faster | Faster |
| Both comparisons | 2.219 | 2.212 | 2.222 | 0.754 | 2.807× [2.681, 3.006] | 2.766× [2.654, 3.019] | 1.001× [0.987, 1.007] | Faster | Faster |
| 27 bins | 1.188 | 1.177 | 1.177 | 0.390 | 2.857× [2.765, 3.093] | 2.807× [2.755, 3.110] | 1.001× [0.965, 1.015] | Faster | Faster |
| 14 bins | 1.032 | 1.035 | 1.045 | 0.364 | 2.769× [2.591, 2.866] | 2.723× [2.548, 2.922] | 1.006× [0.999, 1.009] | Faster | Faster |

## Individual jobs

Each link includes the four warmups and four timed processes.
Times are elapsed seconds for the complete tutorial. Peak RSS in MiB
follows the same arm order. Counts are Rust evaluations in the flux arm.

| Job | CPU | Stock | Repeat | Prior | Flux | RSS | Chi² | Profile | Distrib |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|
| [0](slot0.json) | AMD EPYC 7763 64-Core Processor | 147.160 | 146.985 | 19.144 | 16.866 | 285.0 / 284.8 / 294.1 / 292.9 | 117 | 132 | 115 |
| [1](slot1.json) | Intel(R) Xeon(R) 6975P-C | 90.646 | 90.245 | 12.266 | 10.789 | 284.3 / 284.8 / 294.7 / 293.2 | 117 | 132 | 115 |
| [2](slot2.json) | Intel(R) Xeon(R) 6975P-C | 91.951 | 92.102 | 12.587 | 11.155 | 284.6 / 284.3 / 294.6 / 293.8 | 117 | 132 | 115 |
| [3](slot3.json) | AMD EPYC 9V45 96-Core Processor | 67.463 | 68.146 | 9.402 | 8.398 | 284.4 / 284.2 / 294.4 / 293.1 | 117 | 132 | 115 |
| [4](slot4.json) | AMD EPYC 7763 64-Core Processor | 147.553 | 147.078 | 19.145 | 17.101 | 285.1 / 284.3 / 293.9 / 293.0 | 117 | 132 | 115 |
| [5](slot5.json) | Intel(R) Xeon(R) 6973P-C | 88.701 | 88.320 | 12.826 | 10.966 | 284.9 / 284.6 / 295.0 / 293.4 | 117 | 132 | 115 |
| [6](slot6.json) | AMD EPYC 9V45 96-Core Processor | 74.863 | 77.243 | 10.812 | 9.720 | 284.5 / 284.5 / 294.5 / 293.2 | 117 | 132 | 115 |
| [7](slot7.json) | Intel(R) Xeon(R) 6975P-C | 93.343 | 91.611 | 12.719 | 11.353 | 285.0 / 284.9 / 294.7 / 293.2 | 117 | 132 | 115 |
