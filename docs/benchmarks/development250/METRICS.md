# Palomar missing-pixel measurements

[Interactive results](timings.html) · [Audit](AUDIT.json) · [Trials](raw/measure.jsonl)

A and B repeat stock Astropy. C calls the installed Rastropy function.
Every trial opens two local files and prepares the image and Gaussian kernel.
The two shorter windows partition one invocation. Their medians need
not add to the median total. All elapsed times are in milliseconds.

## Median wall time and ratios of medians

Intervals resample complete rounds jointly. The A/B repeat interval must
fit in [0.95, 1.05] and the A/C lower bound must reach 100 for a pass.
The helper window is a single function call. The primary window includes
all preparation. The direction rule is separate from the 100× criterion.

| Band | Shape | Window | A (ms) | B (ms) | C (ms) | A/B and 95% interval | A/C and 95% interval | Direction | 100× |
|---|---|---|---:|---:|---:|---:|---:|---|---|
| g | 512 × 512 | File to image | 514.382 | 509.656 | 399.950 | 1.009 [0.864, 1.192] | 1.286 [1.141, 1.554] | faster | miss |
| g | 512 × 512 | Preparation | 406.443 | 409.726 | 399.182 | 0.992 [0.836, 1.201] | 1.018 [0.902, 1.273] | inconclusive | — |
| g | 512 × 512 | Helper | 98.571 | 93.023 | 0.720 | 1.060 [0.908, 1.249] | 136.917 [108.183, 157.072] | inconclusive | miss |
| i | 512 × 512 | File to image | 411.098 | 396.277 | 303.759 | 1.037 [0.971, 1.124] | 1.353 [1.249, 1.527] | faster | miss |
| i | 512 × 512 | Preparation | 310.250 | 301.076 | 303.192 | 1.030 [0.952, 1.195] | 1.023 [0.948, 1.161] | inconclusive | — |
| i | 512 × 512 | Helper | 93.038 | 96.425 | 0.572 | 0.965 [0.845, 1.067] | 162.618 [150.100, 172.647] | faster | miss |
| g | 2048 × 2048 | File to image | 2047.297 | 2137.922 | 295.008 | 0.958 [0.887, 1.059] | 6.940 [6.061, 7.438] | faster | miss |
| g | 2048 × 2048 | Preparation | 279.344 | 289.058 | 283.328 | 0.966 [0.915, 1.114] | 0.986 [0.886, 1.127] | inconclusive | — |
| g | 2048 × 2048 | Helper | 1745.900 | 1846.318 | 12.092 | 0.946 [0.877, 1.054] | 144.385 [136.440, 155.428] | inconclusive | miss |
| i | 2048 × 2048 | File to image | 1996.480 | 2100.340 | 288.008 | 0.951 [0.891, 1.063] | 6.932 [6.625, 7.671] | faster | miss |
| i | 2048 × 2048 | Preparation | 295.780 | 294.057 | 275.883 | 1.006 [0.809, 1.120] | 1.072 [1.018, 1.169] | faster | — |
| i | 2048 × 2048 | Helper | 1692.846 | 1767.822 | 12.818 | 0.958 [0.907, 1.027] | 132.064 [120.869, 144.895] | faster | miss |
| g | 4096 × 2048 | File to image | 4346.702 | 4383.625 | 333.662 | 0.992 [0.943, 1.067] | 13.027 [11.628, 14.909] | faster | miss |
| g | 4096 × 2048 | Preparation | 320.431 | 301.760 | 306.264 | 1.062 [0.990, 1.215] | 1.046 [0.908, 1.189] | inconclusive | — |
| g | 4096 × 2048 | Helper | 4025.823 | 4110.636 | 24.645 | 0.979 [0.939, 1.065] | 163.352 [151.707, 176.795] | faster | miss |
| i | 4096 × 2048 | File to image | 4291.499 | 4247.677 | 337.558 | 1.010 [0.967, 1.095] | 12.713 [11.235, 14.320] | faster | miss |
| i | 4096 × 2048 | Preparation | 320.111 | 300.431 | 304.677 | 1.066 [0.913, 1.231] | 1.051 [0.894, 1.167] | inconclusive | — |
| i | 4096 × 2048 | Helper | 3985.399 | 3880.425 | 28.845 | 1.027 [0.973, 1.107] | 138.164 [118.291, 153.343] | faster | miss |

## What if interpolation took no time?

For each original stock A call retain its observed preparation time
and set the remaining time to zero. The ratio of the original median
to the resulting median bounds the gain under those assumptions.
The last column gives the factor by which preparation would still
need to speed up to reach 100×. This calculation was added after
the plan was frozen and does not affect the qualification rule.

| Band | Shape | Stock ms | Preparation ms | Maximum gain with unchanged preparation | Minimum gain needed in preparation |
|---|---|---:|---:|---:|---:|
| g | 512 × 512 | 514.382 | 406.443 | 1.27× | 79.02× |
| i | 512 × 512 | 411.098 | 310.250 | 1.33× | 75.47× |
| g | 2048 × 2048 | 2047.297 | 279.344 | 7.33× | 13.64× |
| i | 2048 × 2048 | 1996.480 | 295.780 | 6.75× | 14.82× |
| g | 4096 × 2048 | 4346.702 | 320.431 | 13.57× | 7.37× |
| i | 4096 × 2048 | 4291.499 | 320.111 | 13.41× | 7.46× |

## Process CPU time and high-water memory

CPU seconds refer to complete invocations. Peak RSS accumulates
across the worker and includes earlier trials and validation.

| Band | Shape | A (s) | B (s) | C (s) | Peak MiB |
|---|---|---:|---:|---:|---:|
| g | 512 × 512 | 0.51435 | 0.50963 | 0.39995 | 221.3 |
| i | 512 × 512 | 0.40644 | 0.39553 | 0.30144 | 221.3 |
| g | 2048 × 2048 | 2.04226 | 2.13483 | 0.29492 | 236.0 |
| i | 2048 × 2048 | 1.99584 | 2.09979 | 0.28492 | 236.0 |
| g | 4096 × 2048 | 4.33715 | 4.27659 | 0.33351 | 396.6 |
| i | 4096 × 2048 | 4.28895 | 4.24582 | 0.33737 | 396.6 |

## Missing samples and remaining gaps

All pixels and all replacement bytes matched the independent
reference on both bands. Raw frames include low-response rows
and are checked for warnings outside the timed experiment.

| Band | Shape | Missing | Replaced | Unresolved | Route |
|---|---|---:|---:|---:|---|
| g | 512 × 512 | 5 | 5 | 0 | Rust |
| i | 512 × 512 | 4 | 4 | 0 | Rust |
| g | 2048 × 2048 | 2,525 | 2,525 | 0 | Rust |
| i | 2048 × 2048 | 2,807 | 2,807 | 0 | Rust |
| g | 4096 × 2048 | 10,778 | 10,778 | 0 | Rust |
| i | 4096 × 2048 | 12,771 | 12,771 | 0 | Rust |
| g | 4128 × 2048 | 76,309 | 40,687 | 35,622 | Astropy |
| i | 4128 × 2048 | 78,300 | 43,308 | 34,992 | Astropy |

## SImMER quick-look registration and image combination

Two offset views of one observed field per filter. The measured function
reads both images, interpolates, registers and combines them, and writes
the FITS and text products. A recorder captures plot inputs. Rendering
and cutout preparation are excluded. Timings are in milliseconds.

[Secondary trials](raw/registration.jsonl)

| Band | A (ms) | B (ms) | C (ms) | A/B and 95% interval | A/C and 95% interval | Direction | 100× |
|---|---:|---:|---:|---:|---:|---|---|
| g | 377.807 | 417.762 | 244.158 | 0.904 [0.823, 1.023] | 1.547 [1.433, 1.655] | inconclusive | miss |
| i | 453.198 | 467.357 | 308.220 | 0.970 [0.845, 1.170] | 1.470 [1.376, 1.740] | faster | miss |

## Separate cube stress test

The six bias frames contain 50,331,648 samples. All 1,603 gaps
were filled. Peak RSS was 1933.3 MiB for stock Astropy
and 491.0 MiB for Rastropy in one fresh process each.
These measurements include input preparation, imports and validation.
