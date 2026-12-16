# Paired CCD reduction measurements

[Method](METHOD.md) · [Correctness](PROOF.md) · [Interactive comparison](results.html)

Times are median batch means in milliseconds. Ratios are medians of paired
wall times with 95% bootstrap intervals. Higher favors the current build.
A/A compares the two stock processes. An unstable control overrides both
speed decisions. The detector sizes share one exposure. Only the guide
is a full project replay.

| Case | Rounds | Stock | Control | Previous | Current | Stock/current | Previous/current | A/A | vs stock | vs previous |
|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| CCDProc guide | 32 | 90.248 | 90.217 | 25.168 | 24.615 | 3.669× [3.648, 3.672] | 1.021× [1.013, 1.027] | 1.000× [0.999, 1.001] | Faster | Inconclusive |
| LFC medium · reduction | 16 | 930.114 | 929.044 | 44.055 | 34.353 | 27.084× [26.857, 27.435] | 1.279× [1.265, 1.294] | 0.999× [0.998, 1.006] | Faster | Faster |
| LFC large · reduction | 12 | 8,132.157 | 8,128.847 | 329.778 | 206.570 | 39.362× [38.857, 39.561] | 1.596× [1.579, 1.604] | 1.000× [1.000, 1.001] | Faster | Faster |
| LFC super · reduction | 8 | 24,998.647 | 24,983.220 | 999.894 | 682.405 | 36.628× [36.589, 36.729] | 1.465× [1.460, 1.468] | 1.001× [0.999, 1.001] | Faster | Faster |
| LFC medium · gain | 16 | 2.312 | 2.274 | 3.167 | 2.577 | 0.900× [0.878, 0.911] | 1.222× [1.211, 1.229] | 1.001× [0.986, 1.028] | Regression | Faster |
| LFC large · gain | 12 | 18.281 | 18.353 | 20.224 | 11.406 | 1.603× [1.583, 1.617] | 1.775× [1.745, 1.788] | 0.985× [0.978, 1.010] | Faster | Faster |
| LFC super · gain | 8 | 45.756 | 45.846 | 46.787 | 25.360 | 1.806× [1.791, 1.823] | 1.847× [1.834, 1.859] | 0.996× [0.991, 1.010] | Faster | Faster |

Cumulative peak worker RSS in MiB includes correctness checks, both cases
on that worker, setup and the warmup.

| Samples | Processor | Stock | Control | Previous | Current |
|---|---|---:|---:|---:|---:|
| [guide](guide.json) | AMD EPYC 9V74 80-Core Processor | 124.8 | 124.4 | 128.8 | 128.1 |
| [medium](medium.json) | INTEL(R) XEON(R) PLATINUM 8573C | 158.6 | 158.3 | 158.4 | 158.5 |
| [large](large.json) | AMD EPYC 7763 64-Core Processor | 440.7 | 440.8 | 444.6 | 435.3 |
| [super](super.json) | AMD EPYC 9V74 80-Core Processor | 1260.7 | 1260.7 | 1265.1 | 1265.0 |

## Follow-up on medium gain correction

[Local diagnostic](overhead.json) in one process with all imports warmed.
Each of 32 balanced rounds includes four visits with eight fresh gain calls
each. Empty scope timings measure opening and closing around a no-op
separately. No subtraction is applied to the gain times.

| Mode | Gain, ms | Empty scope, µs | Stock/mode |
|---|---:|---:|---|
| Stock | 3.116 | — | — |
| Uncertainties | 2.805 | 149.6 | 1.118× [1.093, 1.141] |
| Both | 4.696 | 1682.5 | 0.666× [0.616, 0.696] |
| Control | 3.132 | — | 0.992× [0.926, 1.039] |

The diagnostic control is unstable. This is unscored.
