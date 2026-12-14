# Exposure reductions on six Palomar frames

[Report](REPORT.md) · [Interactive results](timings.html) · [Raw records](raw/measure.jsonl)

A and B are identical unaccelerated calls. C uses the original functions
in `accelerate_sigma_clip`. For the two master-bias clocks, D enables
`accelerate_ccdproc`. For statistics, D calls the local `sigma_clipped_stats`.
The loaded clock is part of the file call. The cube is processed separately.

| Pixels | Measurements | Rejected | Nonconstant ties |
|---|---:|---:|---:|
| 256 × 256 | 393,216 | 24,192 | 34 |
| 1,024 × 1,024 | 6,291,456 | 333,554 | 689 |
| 4,128 × 2,080 | 51,517,440 | 1,788,591 | 7,057 |

Times are medians over eight balanced rounds in seconds. Ratios are
medians divided by medians, with 95% intervals from 10,000 resamples
of complete rounds. The [plan](design.md) defines the drift and interval rules.
The direction column reports which comparisons meet the improvement rule.
The strict test applies to the 100× lower bound and its repeat control.

## Reading files through master bias

| Pixels | A | B | C | D |
|---|---:|---:|---:|---:|
| 256 × 256 | 0.299842 | 0.290658 | 0.307298 | 0.294768 |
| 1,024 × 1,024 | 1.418113 | 1.485461 | 1.149961 | 0.733697 |
| 4,128 × 2,080 | 9.601861 | 9.606234 | 7.031053 | 3.672528 |

| Pixels | A/B control | A/C | A/D | C/D |
|---|---:|---:|---:|---:|
| 256 × 256 | 1.032 [0.827, 1.317] | 0.976 [0.824, 1.353] | 1.017 [0.902, 1.212] | 1.043 [0.879, 1.213] |
| 1,024 × 1,024 | 0.955 [0.869, 1.026] | 1.233 [0.984, 1.354] | 1.933 [1.682, 2.116] | 1.567 [1.370, 1.886] |
| 4,128 × 2,080 | 1.000 [0.951, 1.075] | 1.366 [1.291, 1.538] | 2.615 [2.353, 2.853] | 1.914 [1.735, 1.965] |

| Pixels | Direction | Strict 100× pass |
|---|---|---|
| 256 × 256 | none | none |
| 1,024 × 1,024 | A/D, C/D | none |
| 4,128 × 2,080 | A/C, A/D, C/D | none |

| Pixels | A CPU s | B CPU s | C CPU s | D CPU s | Peak MiB |
|---|---:|---:|---:|---:|---:|
| 256 × 256 | 0.299448 | 0.290594 | 0.307223 | 0.294729 | 214.4 |
| 1,024 × 1,024 | 1.417742 | 1.484776 | 1.149309 | 0.733329 | 440.4 |
| 4,128 × 2,080 | 9.590165 | 9.573747 | 7.019255 | 3.658064 | 640.6 |

## Loaded frames through master bias

| Pixels | A | B | C | D |
|---|---:|---:|---:|---:|
| 256 × 256 | 0.049750 | 0.042119 | 0.038387 | 0.023794 |
| 1,024 × 1,024 | 1.105815 | 1.172738 | 0.850769 | 0.436204 |
| 4,128 × 2,080 | 9.319359 | 9.353508 | 6.710583 | 3.412166 |

| Pixels | A/B control | A/C | A/D | C/D |
|---|---:|---:|---:|---:|
| 256 × 256 | 1.181 [0.937, 1.249] | 1.296 [1.101, 1.470] | 2.091 [1.778, 2.193] | 1.613 [1.442, 1.839] |
| 1,024 × 1,024 | 0.943 [0.812, 1.058] | 1.300 [0.989, 1.512] | 2.535 [2.191, 2.844] | 1.950 [1.663, 2.588] |
| 4,128 × 2,080 | 0.996 [0.938, 1.081] | 1.389 [1.306, 1.548] | 2.731 [2.503, 2.969] | 1.967 [1.841, 2.022] |

| Pixels | Direction | Strict 100× pass |
|---|---|---|
| 256 × 256 | none | none |
| 1,024 × 1,024 | none | none |
| 4,128 × 2,080 | A/C, A/D, C/D | none |

## Prepared cube through clipped statistics

| Pixels | A | B | C | D |
|---|---:|---:|---:|---:|
| 256 × 256 | 0.036623 | 0.037394 | 0.012865 | 0.008959 |
| 1,024 × 1,024 | 0.750473 | 0.740214 | 0.269265 | 0.235272 |
| 4,128 × 2,080 | 6.640522 | 6.981981 | 2.104748 | 1.675056 |

| Pixels | A/B control | A/C | A/D | C/D |
|---|---:|---:|---:|---:|
| 256 × 256 | 0.979 [0.901, 1.015] | 2.847 [2.511, 2.993] | 4.088 [3.711, 4.292] | 1.436 [1.377, 1.552] |
| 1,024 × 1,024 | 1.014 [0.899, 1.108] | 2.787 [2.645, 3.024] | 3.190 [3.011, 3.684] | 1.144 [1.030, 1.273] |
| 4,128 × 2,080 | 0.951 [0.854, 1.078] | 3.155 [2.813, 3.746] | 3.964 [3.483, 4.421] | 1.257 [1.072, 1.349] |

| Pixels | Direction | Strict 100× pass |
|---|---|---|
| 256 × 256 | A/C, A/D, C/D | none |
| 1,024 × 1,024 | A/C, A/D, C/D | none |
| 4,128 × 2,080 | A/C, A/D, C/D | none |

| Pixels | A CPU s | B CPU s | C CPU s | D CPU s | Peak MiB |
|---|---:|---:|---:|---:|---:|
| 256 × 256 | 0.036633 | 0.037422 | 0.012875 | 0.008969 | 214.4 |
| 1,024 × 1,024 | 0.750162 | 0.739874 | 0.269101 | 0.235253 | 440.4 |
| 4,128 × 2,080 | 6.632328 | 6.934342 | 2.103386 | 1.674401 | 818.7 |

Peak memory is cumulative for the process, including data checks and
previous jobs. It cannot be attributed to any one implementation.
