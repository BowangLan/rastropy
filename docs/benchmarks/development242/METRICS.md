# Six-exposure CCD measurements

[Report](REPORT.md) · [Interactive view](timings.html) · [Audit](AUDIT.json) · [Journals](raw/measure.jsonl)

## Detector samples

| Pixels per image | Exposures | Values | Rejected | Exact ties on nonconstant stacks |
|---|---:|---:|---:|---:|
| 256 × 256 | 6 | 393,216 | 24,192 | 34 |
| 1,024 × 1,024 | 6 | 6,291,456 | 333,554 | 689 |
| 4,128 × 2,080 | 6 | 51,517,440 | 1,788,591 | 7,057 |

## Median wall times in seconds

A is CCDProc's default NumPy masked reducers and B is Astropy's named mean/std
algorithm. A₂ and B₂ repeat the original calls. R and S enable the Rust scope
on A and B respectively. Each cell summarizes 12 rounds after one warmup.
Loaded to master sits inside the file call. Standalone clipping is a separate
call on the same positions. Adding or subtracting these medians would conflate
different measurements.

### File to master

| Pixels | A | A₂ | R | B | B₂ | S |
|---|---:|---:|---:|---:|---:|---:|
| 256 × 256 | 0.267512 | 0.239865 | 0.261240 | 0.249681 | 0.261362 | 0.241674 |
| 1,024 × 1,024 | 1.985403 | 2.069856 | 1.556666 | 1.397882 | 1.443045 | 1.371327 |
| 4,128 × 2,080 | 10.099602 | 10.363241 | 7.527384 | 7.701164 | 7.697630 | 6.677438 |

### Loaded to master

| Pixels | A | A₂ | R | B | B₂ | S |
|---|---:|---:|---:|---:|---:|---:|
| 256 × 256 | 0.046978 | 0.043639 | 0.039911 | 0.040588 | 0.038723 | 0.033479 |
| 1,024 × 1,024 | 1.664735 | 1.720693 | 1.198852 | 1.097924 | 1.150298 | 1.069715 |
| 4,128 × 2,080 | 9.720340 | 9.724319 | 7.156800 | 7.397158 | 7.309100 | 6.339404 |

### Standalone clip

| Pixels | A | A₂ | R | B | B₂ | S |
|---|---:|---:|---:|---:|---:|---:|
| 256 × 256 | 0.021538 | 0.020333 | 0.008361 | 0.008137 | 0.008742 | 0.003785 |
| 1,024 × 1,024 | 0.552343 | 0.573177 | 0.143197 | 0.128298 | 0.121625 | 0.036006 |
| 4,128 × 2,080 | 6.527379 | 6.473139 | 1.408521 | 1.546548 | 1.512258 | 0.560132 |

## Speed and drift

Ratios above one favor the scoped call. Brackets give 95% bootstrap intervals
from 10,000 resamples of complete rounds. The [plan](design.md) sets the
directional and strict 100× tests. Each configuration has a separate control
comparing its two identical original calls.

### Default callbacks · A/R and A/A₂

| Pixels | Clock | Speed | Control | Direction | 100× pass |
|---|---|---:|---:|---|---|
| 256 × 256 | File to master | 1.024 [0.885, 1.083] | 1.115 [0.999, 1.227] | inconclusive | no |
| 256 × 256 | Loaded to master | 1.177 [0.995, 1.365] | 1.076 [0.918, 1.221] | inconclusive | no |
| 256 × 256 | Standalone clip | 2.576 [2.164, 3.166] | 1.059 [0.885, 1.294] | inconclusive | no |
| 1,024 × 1,024 | File to master | 1.275 [1.054, 1.363] | 0.959 [0.822, 1.026] | faster | no |
| 1,024 × 1,024 | Loaded to master | 1.389 [1.064, 1.522] | 0.967 [0.799, 1.060] | faster | no |
| 1,024 × 1,024 | Standalone clip | 3.857 [3.530, 4.573] | 0.964 [0.918, 1.122] | faster | no |
| 4,128 × 2,080 | File to master | 1.342 [1.282, 1.424] | 0.975 [0.925, 1.044] | faster | no |
| 4,128 × 2,080 | Loaded to master | 1.358 [1.281, 1.431] | 1.000 [0.927, 1.054] | faster | no |
| 4,128 × 2,080 | Standalone clip | 4.634 [3.882, 5.190] | 1.008 [0.816, 1.157] | faster | no |

### Named · B/S and B/B₂

| Pixels | Clock | Speed | Control | Direction | 100× pass |
|---|---|---:|---:|---|---|
| 256 × 256 | File to master | 1.033 [0.959, 1.279] | 0.955 [0.810, 1.161] | inconclusive | no |
| 256 × 256 | Loaded to master | 1.212 [1.044, 1.550] | 1.048 [0.930, 1.356] | faster | no |
| 256 × 256 | Standalone clip | 2.150 [1.902, 2.298] | 0.931 [0.785, 1.030] | inconclusive | no |
| 1,024 × 1,024 | File to master | 1.019 [0.835, 1.141] | 0.969 [0.784, 1.085] | inconclusive | no |
| 1,024 × 1,024 | Loaded to master | 1.026 [0.821, 1.186] | 0.954 [0.782, 1.098] | inconclusive | no |
| 1,024 × 1,024 | Standalone clip | 3.563 [3.139, 3.980] | 1.055 [0.722, 1.139] | inconclusive | no |
| 4,128 × 2,080 | File to master | 1.153 [1.074, 1.259] | 1.000 [0.921, 1.092] | faster | no |
| 4,128 × 2,080 | Loaded to master | 1.167 [1.086, 1.270] | 1.012 [0.925, 1.096] | faster | no |
| 4,128 × 2,080 | Standalone clip | 2.761 [2.146, 3.314] | 1.023 [0.873, 1.237] | faster | no |

### Alternative algorithm · B/R

These cases compare different reducer configurations. Values below one
favor original named mean/std. The master images agree exactly. The
standalone calls have different bounds and state contracts.

| Pixels | File to master | Loaded to master | Standalone clip |
|---|---:|---:|---:|
| 256 × 256 | 0.956 [0.854, 1.154] | 1.017 [0.921, 1.296] | 0.973 [0.892, 1.065] |
| 1,024 × 1,024 | 0.898 [0.725, 0.985] | 0.916 [0.696, 1.047] | 0.896 [0.767, 1.056] |
| 4,128 × 2,080 | 1.023 [0.941, 1.131] | 1.034 [0.942, 1.131] | 1.098 [0.982, 1.309] |

## Resources

File workflow median CPU seconds and the cumulative peak resident memory
of the entire worker by the end of each tier. Verification and preceding
roles can contribute to the memory peak. It cannot be assigned to a single role.

| Pixels | A | A₂ | R | B | B₂ | S | Peak MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| 256 × 256 | 0.267441 | 0.239184 | 0.261159 | 0.249669 | 0.261260 | 0.241579 | 216.4 |
| 1,024 × 1,024 | 1.984765 | 2.068881 | 1.553053 | 1.397509 | 1.442404 | 1.370727 | 487.2 |
| 4,128 × 2,080 | 10.094423 | 10.354966 | 7.523056 | 7.696685 | 7.693851 | 6.647195 | 1605.6 |
