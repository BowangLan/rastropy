# Image display intervals

Times are elapsed seconds,
with medians by configuration and paired medians with 95% bootstrap
intervals by comparison. The [protocol](METHOD.md) defines stability,
timing boundaries and sample sizes. For the guide, previous includes
Gaussian rendering. For detector files, previous includes FITS reading.
Current adds display percentiles. Only the hosted guide is used for the project ledger.
Compare within rows. The execution table gives the revision for each task.

## Complete operations

| Workload | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---|---|---|---|---|
| Photutils guide · hosted | 0.47028 | 0.47079 | 0.41705 | 0.41756 | 1.131× [1.122, 1.136] | 1.005× [0.997, 1.007] | 0.998× [0.993, 1.003] | Faster | Inconclusive |
| Photutils guide · local | 1.00373 | 1.04378 | 1.06285 | 0.99412 | 1.031× [0.969, 1.107] | 1.062× [0.912, 1.194] | 0.962× [0.912, 1.024] | Unstable control | Unstable control |
| VV124 · one exposure | 0.24325 | 0.27345 | 0.24956 | 0.09116 | 3.170× [1.946, 3.676] | 3.231× [2.057, 3.620] | 0.892× [0.798, 1.086] | Unstable control | Unstable control |
| Flats and science · 8 frames | 1.91516 | 1.92194 | 2.34214 | 0.92839 | 2.263× [1.405, 2.464] | 2.683× [2.202, 3.477] | 1.013× [0.917, 1.164] | Unstable control | Unstable control |
| All 24 detector frames | 4.32854 | 4.59809 | 5.75192 | 1.31125 | 3.446× [3.187, 3.832] | 4.055× [3.729, 4.431] | 0.976× [0.871, 1.039] | Unstable control | Unstable control |
| Row correction · 8 frames | 3.39672 | 3.33868 | 3.04736 | 1.50014 | 2.291× [2.097, 2.441] | 2.025× [1.830, 2.077] | 1.015× [0.996, 1.062] | Unstable control | Unstable control |
| Full-resolution FITS to PNG | 3.30530 | 3.45485 | 3.34435 | 3.20320 | 1.082× [0.968, 1.122] | 1.042× [0.998, 1.188] | 0.967× [0.885, 1.033] | Unstable control | Unstable control |

## Time inside simple_norm

Includes construction of the interval and normalization object for
all frames, measured in the same visits. Excludes reading, applying
the stretch, generating thumbnails and writing the sheet.

| Workload | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---|---|---|---|---|
| VV124 · one exposure | 0.13171 | 0.15357 | 0.17884 | 0.01176 | 11.617× [9.869, 13.099] | 15.024× [12.444, 15.705] | 0.917× [0.755, 1.021] | Unstable control | Unstable control |
| Flats and science · 8 frames | 0.95137 | 1.02089 | 1.37277 | 0.10786 | 9.326× [7.718, 11.050] | 14.141× [11.060, 17.274] | 0.999× [0.940, 1.087] | Unstable control | Unstable control |
| All 24 detector frames | 2.92046 | 3.06013 | 4.02116 | 0.25351 | 11.345× [10.106, 12.537] | 15.539× [14.117, 16.135] | 0.973× [0.926, 1.033] | Unstable control | Unstable control |
| Row correction · 8 frames | 1.92933 | 1.99345 | 1.96094 | 0.54379 | 3.606× [3.491, 3.901] | 3.660× [3.383, 3.791] | 1.040× [0.931, 1.103] | Unstable control | Unstable control |

## Process CPU seconds

Median over complete timed visits.

| Workload | Stock | Control | Previous | Current |
|---|---:|---:|---:|---:|
| Photutils guide · hosted | 0.47026 | 0.47076 | 0.41673 | 0.41754 |
| Photutils guide · local | 0.99824 | 1.02868 | 1.01556 | 0.98090 |
| VV124 · one exposure | 0.24322 | 0.27295 | 0.24772 | 0.08977 |
| Flats and science · 8 frames | 1.75930 | 1.72492 | 2.13896 | 0.85172 |
| All 24 detector frames | 4.30611 | 4.47927 | 5.52189 | 1.22326 |
| Row correction · 8 frames | 3.34319 | 3.33745 | 3.00030 | 1.49923 |
| Full-resolution FITS to PNG | 3.29379 | 3.43511 | 3.34335 | 3.18370 |

## Process peak RSS in MiB

One fresh worker per configuration. These figures include interpreter
startup, input checks, imports and the audited operation. Sampling stops
before decoding the generated PNG for validation.

| Workload | Stock | Control | Previous | Current |
|---|---:|---:|---:|---:|
| Photutils guide · hosted | 200.44 | 200.14 | 200.83 | 200.81 |
| Photutils guide · local | 187.84 | 187.82 | 188.34 | 188.49 |
| VV124 · one exposure | 163.50 | 163.60 | 171.11 | 134.23 |
| Flats and science · 8 frames | 181.70 | 176.70 | 169.98 | 146.61 |
| All 24 detector frames | 184.84 | 183.89 | 174.79 | 151.49 |
| Row correction · 8 frames | 221.92 | 221.94 | 231.07 | 167.08 |
| Full-resolution FITS to PNG | 454.56 | 454.75 | 455.00 | 453.96 |

## Execution and parity

The gate compares every recorded output and requires the expected
native call counts before pairwise timing.

| Workload | CPU model | Rounds | Rust intervals per visit in audit | Revision |
|---|---|---:|---:|---|
| Photutils guide · hosted | AMD EPYC 7763 64-Core Processor | 20 | 1 | [95d5b221](https://github.com/BowangLan/rastropy/commit/95d5b221af51bbad8a60aad6aac8add8d373e897) |
| Photutils guide · local | AMD EPYC Processor (with IBPB) | 20 | 1 | [95d5b221](https://github.com/BowangLan/rastropy/commit/95d5b221af51bbad8a60aad6aac8add8d373e897) |
| VV124 · one exposure | AMD EPYC Processor (with IBPB) | 12 | 1 | [da77d037](https://github.com/BowangLan/rastropy/commit/da77d0377999989d29ceccff34d16b3fd3e3f5f3) |
| Flats and science · 8 frames | AMD EPYC Processor (with IBPB) | 12 | 8 | [da77d037](https://github.com/BowangLan/rastropy/commit/da77d0377999989d29ceccff34d16b3fd3e3f5f3) |
| All 24 detector frames | AMD EPYC Processor (with IBPB) | 12 | 24 | [da77d037](https://github.com/BowangLan/rastropy/commit/da77d0377999989d29ceccff34d16b3fd3e3f5f3) |
| Row correction · 8 frames | AMD EPYC Processor (with IBPB) | 12 | 8 | [da77d037](https://github.com/BowangLan/rastropy/commit/da77d0377999989d29ceccff34d16b3fd3e3f5f3) |
| Full-resolution FITS to PNG | AMD EPYC Processor (with IBPB) | 12 | 1 | [da77d037](https://github.com/BowangLan/rastropy/commit/da77d0377999989d29ceccff34d16b3fd3e3f5f3) |

Between the two guide hosts, 28 of 28 stock observations were identical.
