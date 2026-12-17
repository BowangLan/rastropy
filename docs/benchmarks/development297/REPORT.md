# Sampling cosmologies with independent proposals

Measured revision `f0067405a0f7fbc92a796552782e89fca384c42c`. Each result uses ten paired
rounds following an unscored audit. Stock and control both use the original
packages. Previous enables six scopes. Serial and parallel enable just the
ensemble scope. The parallel configuration alone uses multiple CPUs.
See the [fixed protocol](METHOD.md) for clocks, scheduling and thresholds.

All time columns are median elapsed seconds. Ratios are medians of paired
ratios, with percentile 95% intervals from 10,000 round resamples. An
unstable stock/control comparison makes the corresponding conclusions
inconclusive. Clock stability is checked separately for each boundary.

## Complete operation

Includes scope setup and exit, simulation and rendering or file parsing.

| Task | Stock | Control | Previous | Serial | Parallel |
|---|---:|---:|---:|---:|---:|
| Three-lens notebook | 134.09305 | 135.52652 | 7.68434 | 2.71078 | 1.44230 |
| J1206 · 67,570 samples | 0.48896 | 0.48738 | 0.10668 | 0.07781 | 0.07166 |
| RXJ1131 · 500,000 samples | 0.91520 | 0.91824 | 0.31774 | 0.25729 | 0.20628 |
| PG 1115 · 3,626,960 samples | 3.65176 | 3.66199 | 1.87995 | 1.61924 | 1.07504 |

| Task | Numerator / denominator | Paired speedup [95% interval] | Assessment |
|---|---|---:|---|
| Three-lens notebook | stock / serial | 50.171× [48.606, 51.814] | Faster |
| Three-lens notebook | previous / serial | 2.827× [2.774, 2.903] | Faster |
| Three-lens notebook | stock / parallel | 94.842× [89.972, 96.568] | Faster |
| Three-lens notebook | serial / parallel | 1.897× [1.850, 1.910] | Faster |
| Three-lens notebook | stock / control | 1.001× [0.953, 1.020] | Stable |
| J1206 · 67,570 samples | stock / serial | 6.266× [6.232, 6.320] | Faster |
| J1206 · 67,570 samples | previous / serial | 1.367× [1.344, 1.404] | Faster |
| J1206 · 67,570 samples | stock / parallel | 6.853× [6.801, 6.921] | Faster |
| J1206 · 67,570 samples | serial / parallel | 1.093× [1.086, 1.099] | Faster |
| J1206 · 67,570 samples | stock / control | 1.007× [0.998, 1.016] | Stable |
| RXJ1131 · 500,000 samples | stock / serial | 3.558× [3.528, 3.609] | Faster |
| RXJ1131 · 500,000 samples | previous / serial | 1.237× [1.224, 1.259] | Faster |
| RXJ1131 · 500,000 samples | stock / parallel | 4.395× [4.336, 4.453] | Faster |
| RXJ1131 · 500,000 samples | serial / parallel | 1.241× [1.210, 1.254] | Faster |
| RXJ1131 · 500,000 samples | stock / control | 1.005× [0.984, 1.010] | Stable |
| PG 1115 · 3,626,960 samples | stock / serial | 2.237× [2.148, 2.335] | Faster |
| PG 1115 · 3,626,960 samples | previous / serial | 1.169× [1.142, 1.214] | Faster |
| PG 1115 · 3,626,960 samples | stock / parallel | 3.370× [3.290, 3.443] | Faster |
| PG 1115 · 3,626,960 samples | serial / parallel | 1.498× [1.442, 1.531] | Faster |
| PG 1115 · 3,626,960 samples | stock / control | 1.002× [0.971, 1.028] | Stable |

## Sampling or evaluation

Includes just the notebook sampling cell, or sampler creation, evaluation and scope exit after loading the file.

| Task | Stock | Control | Previous | Serial | Parallel |
|---|---:|---:|---:|---:|---:|
| Three-lens notebook | 134.00354 | 135.44018 | 7.58447 | 2.60743 | 1.33439 |
| J1206 · 67,570 samples | 0.44491 | 0.44329 | 0.04955 | 0.01771 | 0.01067 |
| RXJ1131 · 500,000 samples | 0.81391 | 0.81457 | 0.20471 | 0.13913 | 0.08858 |
| PG 1115 · 3,626,960 samples | 3.09853 | 3.12862 | 1.34878 | 1.06688 | 0.53447 |

| Task | Numerator / denominator | Paired speedup [95% interval] | Assessment |
|---|---|---:|---|
| Three-lens notebook | stock / serial | 52.056× [50.435, 53.816] | Faster |
| Three-lens notebook | previous / serial | 2.897× [2.847, 2.978] | Faster |
| Three-lens notebook | stock / parallel | 102.040× [96.838, 104.250] | Faster |
| Three-lens notebook | serial / parallel | 1.968× [1.921, 1.981] | Faster |
| Three-lens notebook | stock / control | 1.001× [0.953, 1.020] | Stable |
| J1206 · 67,570 samples | stock / serial | 25.149× [25.015, 25.529] | Faster |
| J1206 · 67,570 samples | previous / serial | 2.797× [2.755, 2.911] | Faster |
| J1206 · 67,570 samples | stock / parallel | 41.657× [40.668, 42.807] | Faster |
| J1206 · 67,570 samples | serial / parallel | 1.660× [1.611, 1.689] | Faster |
| J1206 · 67,570 samples | stock / control | 1.007× [1.000, 1.017] | Stable |
| RXJ1131 · 500,000 samples | stock / serial | 5.809× [5.768, 5.907] | Faster |
| RXJ1131 · 500,000 samples | previous / serial | 1.465× [1.457, 1.503] | Faster |
| RXJ1131 · 500,000 samples | stock / parallel | 9.120× [9.049, 9.234] | Faster |
| RXJ1131 · 500,000 samples | serial / parallel | 1.566× [1.548, 1.587] | Faster |
| RXJ1131 · 500,000 samples | stock / control | 1.004× [0.982, 1.008] | Stable |
| PG 1115 · 3,626,960 samples | stock / serial | 2.841× [2.806, 3.033] | Faster |
| PG 1115 · 3,626,960 samples | previous / serial | 1.289× [1.231, 1.333] | Faster |
| PG 1115 · 3,626,960 samples | stock / parallel | 5.840× [5.670, 5.974] | Faster |
| PG 1115 · 3,626,960 samples | serial / parallel | 1.988× [1.898, 2.062] | Faster |
| PG 1115 · 3,626,960 samples | stock / control | 1.004× [0.960, 1.023] | Stable |

## CPU and memory use

Process CPU time in seconds sums all threads and covers the complete
operation. Values are medians over the ten timed visits. Numbers in
parentheses are maximum process RSS in MiB including audit and setup.

| Task | Stock | Control | Previous | Serial | Parallel |
|---|---:|---:|---:|---:|---:|
| Three-lens notebook | 134.0686 (343.2) | 135.5041 (343.0) | 7.6836 (340.3) | 2.7105 (340.2) | 4.5098 (340.2) |
| J1206 · 67,570 samples | 0.4889 (308.6) | 0.4873 (308.4) | 0.1067 (309.0) | 0.0778 (307.9) | 0.0876 (307.9) |
| RXJ1131 · 500,000 samples | 0.9151 (335.5) | 0.9181 (335.7) | 0.3177 (336.1) | 0.2573 (336.3) | 0.3045 (336.1) |
| PG 1115 · 3,626,960 samples | 3.6515 (548.8) | 3.6617 (548.4) | 1.8797 (558.7) | 1.6191 (552.9) | 1.8166 (553.0) |

| Task | Reported CPU | Serial CPU | Parallel CPUs |
|---|---|---:|---|
| Three-lens notebook | AMD EPYC 9V45 96-Core Processor | 0 | 0, 1, 2, 3 |
| J1206 · 67,570 samples | AMD EPYC 7763 64-Core Processor | 0 | 0, 1, 2, 3 |
| RXJ1131 · 500,000 samples | INTEL(R) XEON(R) PLATINUM 8573C | 0 | 0, 1, 2, 3 |
| PG 1115 · 3,626,960 samples | Intel(R) Xeon(R) 6973P-C | 0 | 0, 1, 2, 3 |

## Single-worker budget for a 100× speedup

For each round, take one hundredth of the stock elapsed time and
subtract the serial time outside the inner clock. The remainder
is the time available for sampling or evaluation, holding the
other stages fixed. Negative values imply that accelerating only
the inner stage cannot achieve 100× in that round. Values are medians
in milliseconds.

| Task | Target total | Outside | Remaining | Over budget / 10 |
|---|---:|---:|---:|---:|
| Three-lens notebook | 1340.931 | 100.954 | 1239.890 | 0 |
| J1206 · 67,570 samples | 4.890 | 60.202 | -55.333 | 10 |
| RXJ1131 · 500,000 samples | 9.152 | 117.142 | -107.996 | 10 |
| PG 1115 · 3,626,960 samples | 36.518 | 543.549 | -507.189 | 10 |

## Numerical cross-check

Largest absolute error versus a separate [integration and extended
precision density sum](science.py) across 32 Hubble constants per lens.
All five configurations must also agree byte for byte on each host.

| Lens | Hubble constant | Log density |
|---|---:|---:|
| J1206 · 67,570 samples | 0 | 3.1974e-14 |
| RXJ1131 · 500,000 samples | 0 | 1.7408e-13 |
| PG 1115 · 3,626,960 samples | 0 | 4.3343e-13 |
