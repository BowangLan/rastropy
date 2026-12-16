# M17 on a shared CPU allocation

[Method](METHOD.md) · [Interactive comparison](results.html) · [Parity](PROOF.md)

Each row shows median elapsed seconds and paired ratios with 95%
percentile bootstrap intervals over eight rounds. Higher ratios favor
the denominator. The control is a second stock run. Serial and parallel
use the same optimized wheel. Only the complete super mosaic counts
toward the project target. The changing detector test disables caching.

## Mosaic workflow

| Cut | Stock | Control | Serial | Parallel | Stock/parallel | Serial/parallel | Stock/control | vs stock | vs serial |
|---|---:|---:|---:|---:|---|---|---|---|---|
| [medium](medium.json) | 1.07395 | 1.06184 | 0.61471 | 0.39803 | 2.667× [2.569, 2.763] | 1.521× [1.468, 1.578] | 1.012× [0.984, 1.044] | Faster | Faster |
| [large](large.json) | 3.17399 | 3.17651 | 1.76348 | 1.14292 | 2.774× [2.754, 2.809] | 1.537× [1.532, 1.550] | 1.001× [0.992, 1.006] | Faster | Faster |
| [super](super.json) | 13.04329 | 13.01455 | 7.39792 | 5.94947 | 2.186× [2.171, 2.195] | 1.236× [1.229, 1.246] | 1.002× [0.994, 1.006] | Faster | Faster |

## Changing detectors

| Cut | Stock | Control | Serial | Parallel | Stock/parallel | Serial/parallel | Stock/control | vs stock | vs serial |
|---|---:|---:|---:|---:|---|---|---|---|---|
| [medium](medium.json) | 0.45441 | 0.44849 | 0.37094 | 0.16336 | 2.770× [2.716, 2.801] | 2.266× [2.191, 2.298] | 1.013× [0.986, 1.052] | Unstable control | Unstable control |
| [large](large.json) | 2.69800 | 2.70428 | 2.14485 | 0.90110 | 2.988× [2.956, 3.010] | 2.377× [2.355, 2.390] | 1.000× [0.993, 1.005] | Faster | Faster |
| [super](super.json) | 11.04683 | 11.06279 | 9.21593 | 3.72675 | 2.959× [2.955, 2.985] | 2.478× [2.466, 2.484] | 0.998× [0.996, 1.002] | Faster | Faster |

## First mapping

| Cut | Stock | Control | Serial | Parallel | Stock/parallel | Serial/parallel | Stock/control | vs stock | vs serial |
|---|---:|---:|---:|---:|---|---|---|---|---|
| [medium](medium.json) | 0.22808 | 0.22414 | 0.20042 | 0.09583 | 2.384× [2.299, 2.420] | 2.091× [2.030, 2.117] | 1.010× [1.004, 1.045] | Faster | Faster |
| [large](large.json) | 0.68791 | 0.69015 | 0.58874 | 0.27648 | 2.493× [2.455, 2.520] | 2.128× [2.105, 2.145] | 0.998× [0.986, 1.005] | Faster | Faster |
| [super](super.json) | 1.38282 | 1.38511 | 1.23832 | 0.55044 | 2.510× [2.485, 2.532] | 2.251× [2.215, 2.262] | 0.997× [0.991, 1.002] | Faster | Faster |

## Both mapping calls

| Cut | Stock | Control | Serial | Parallel | Stock/parallel | Serial/parallel | Stock/control | vs stock | vs serial |
|---|---:|---:|---:|---:|---|---|---|---|---|
| [medium](medium.json) | 0.45663 | 0.44870 | 0.20408 | 0.09967 | 4.577× [4.454, 4.674] | 2.050× [1.991, 2.074] | 1.016× [1.006, 1.025] | Faster | Faster |
| [large](large.json) | 1.36237 | 1.36798 | 0.60223 | 0.28957 | 4.697× [4.644, 4.791] | 2.080× [2.057, 2.094] | 0.997× [0.994, 1.006] | Faster | Faster |
| [super](super.json) | 2.76201 | 2.76387 | 1.25164 | 0.56385 | 4.893× [4.854, 4.941] | 2.221× [2.186, 2.233] | 0.999× [0.993, 1.004] | Faster | Faster |

## Repeat mapping

| Cut | Stock | Control | Serial | Parallel | Stock/parallel | Serial/parallel | Stock/control | vs stock | vs serial |
|---|---:|---:|---:|---:|---|---|---|---|---|
| [medium](medium.json) | 0.22736 | 0.22514 | 0.00363 | 0.00362 | 61.969× [60.559, 64.397] | 1.016× [0.945, 1.042] | 1.016× [0.994, 1.031] | Faster | Inconclusive |
| [large](large.json) | 0.67608 | 0.67770 | 0.01372 | 0.01319 | 51.039× [49.288, 52.243] | 1.036× [0.996, 1.069] | 1.000× [0.990, 1.007] | Faster | Inconclusive |
| [super](super.json) | 1.38118 | 1.37804 | 0.01339 | 0.01337 | 103.403× [102.316, 105.873] | 1.002× [0.997, 1.013] | 1.003× [0.990, 1.006] | Faster | Inconclusive |

## Process CPU time

Median CPU seconds summed across process threads. An increase relative
to elapsed time can reflect additional CPU usage by parallel workers.

| Cut | Operation | Stock | Control | Serial | Parallel |
|---|---|---:|---:|---:|---:|
| medium | Mosaic workflow | 1.07365 | 1.06091 | 0.61445 | 0.85133 |
| large | Mosaic workflow | 3.17386 | 3.17590 | 1.76310 | 2.44130 |
| super | Mosaic workflow | 13.03661 | 13.00824 | 7.39678 | 8.77475 |
| medium | Changing detectors | 0.45439 | 0.44846 | 0.37089 | 0.59934 |
| large | Changing detectors | 2.69769 | 2.70452 | 2.14456 | 3.45505 |
| super | Changing detectors | 11.04326 | 11.05476 | 9.21532 | 14.28652 |
| medium | First mapping | 0.22807 | 0.22414 | 0.20042 | 0.31575 |
| large | First mapping | 0.68790 | 0.69010 | 0.58874 | 0.91852 |
| super | First mapping | 1.38272 | 1.38308 | 1.23823 | 1.88074 |
| medium | Both mapping calls | 0.45659 | 0.44868 | 0.20409 | 0.31950 |
| large | Both mapping calls | 1.36234 | 1.36787 | 0.60224 | 0.93209 |
| super | Both mapping calls | 2.76178 | 2.76090 | 1.25155 | 1.89414 |
| medium | Repeat mapping | 0.22732 | 0.22513 | 0.00364 | 0.00362 |
| large | Repeat mapping | 0.67606 | 0.67765 | 0.01372 | 0.01319 |
| super | Repeat mapping | 1.37975 | 1.37794 | 0.01340 | 0.01337 |

## Memory and work

Maximum cumulative RSS in MiB over all visits including warmup, measured
after the mosaic and after the final detector. The second peak includes
earlier allocations. Retained cache payload is reported separately.

| Cut | Through | Stock | Control | Serial | Parallel |
|---|---|---:|---:|---:|---:|
| medium | mosaic | 279.9 | 284.0 | 283.4 | 303.1 |
| medium | changing | 311.3 | 311.9 | 283.4 | 303.1 |
| large | mosaic | 340.9 | 341.2 | 345.0 | 365.5 |
| large | changing | 472.9 | 473.0 | 397.5 | 417.9 |
| super | mosaic | 627.0 | 626.8 | 768.3 | 788.0 |
| super | changing | 915.6 | 915.6 | 835.5 | 855.5 |

Parallel mosaic dispatch per visit. Partitions are the maximum assigned
to a single map. CPU allocation is the number of eligible logical CPUs.

| Cut | CPU model | CPUs | Maps | Parallel maps | Partitions | Hits | Cache MiB |
|---|---|---:|---:|---:|---:|---:|---:|
| medium | AMD EPYC 9V45 96-Core Processor | 4 | 2 | 2 | 4 | 2 | 32.1 |
| large | INTEL(R) XEON(R) PLATINUM 8573C | 4 | 4 | 4 | 4 | 4 | 64.3 |
| super | AMD EPYC 9V74 80-Core Processor | 4 | 8 | 8 | 4 | 16 | 128.6 |
