# Image interpolation and M17 mosaics

[Method](METHOD.md) · [Interactive comparison](results.html) · [Parity](PROOF.md)

Each row shows median elapsed seconds and paired ratios with 95%
percentile bootstrap intervals over eight rounds. Higher ratios favor
the denominator. The control is a second stock run. Mapping and sample
use the same wheel. Both accelerate coordinate transforms. Only sample
uses Rust for interpolation. The complete super mosaic is the selected
workflow. Both sampling diagnostics use full grids prepared before timing.

## Mosaic workflow

| Cut | Stock | Control | Mapping | Sample | Stock/sample | Mapping/sample | Stock/control | vs stock | vs mapping |
|---|---:|---:|---:|---:|---|---|---|---|---|
| [medium](medium.json) | 1.31116 | 1.31391 | 0.48477 | 0.42224 | 3.097× [3.085, 3.105] | 1.144× [1.137, 1.151] | 0.998× [0.993, 1.000] | Faster | Faster |
| [large](large.json) | 3.36390 | 3.35895 | 1.15406 | 0.98010 | 3.421× [3.402, 3.454] | 1.177× [1.167, 1.209] | 1.000× [0.995, 1.009] | Faster | Faster |
| [super](super.json) | 11.04129 | 11.04611 | 5.67173 | 5.24436 | 2.105× [2.085, 2.121] | 1.081× [1.077, 1.089] | 1.000× [0.992, 1.005] | Faster | Faster |

## Bilinear sampling

| Cut | Stock | Control | Mapping | Sample | Stock/sample | Mapping/sample | Stock/control | vs stock | vs mapping |
|---|---:|---:|---:|---:|---|---|---|---|---|
| [medium](medium.json) | 0.05159 | 0.05164 | 0.05905 | 0.01675 | 3.084× [3.023, 3.104] | 3.507× [3.482, 3.552] | 0.993× [0.985, 1.014] | Faster | Faster |
| [large](large.json) | 0.19892 | 0.19151 | 0.18789 | 0.06270 | 3.172× [2.993, 3.231] | 2.996× [2.955, 3.042] | 1.044× [0.987, 1.112] | Unstable control | Unstable control |
| [super](super.json) | 0.50911 | 0.50990 | 0.51871 | 0.14509 | 3.499× [3.464, 3.542] | 3.573× [3.509, 3.628] | 0.988× [0.970, 1.035] | Faster | Faster |

## Nearest neighbor

| Cut | Stock | Control | Mapping | Sample | Stock/sample | Mapping/sample | Stock/control | vs stock | vs mapping |
|---|---:|---:|---:|---:|---|---|---|---|---|
| [medium](medium.json) | 0.04635 | 0.04144 | 0.04948 | 0.01678 | 2.618× [2.419, 2.898] | 2.935× [2.877, 3.030] | 0.990× [0.957, 1.189] | Unstable control | Unstable control |
| [large](large.json) | 0.16785 | 0.16868 | 0.16560 | 0.06006 | 2.801× [2.746, 2.912] | 2.737× [2.645, 2.851] | 1.000× [0.983, 1.016] | Faster | Faster |
| [super](super.json) | 0.52181 | 0.52473 | 0.53031 | 0.14128 | 3.666× [3.642, 3.742] | 3.747× [3.710, 3.808] | 0.984× [0.973, 1.026] | Faster | Faster |

## Process CPU time

Median CPU seconds summed across process threads. An increase relative
to elapsed time can reflect additional CPU usage by parallel workers.

| Cut | Operation | Stock | Control | Mapping | Sample |
|---|---|---:|---:|---:|---:|
| medium | Mosaic workflow | 1.31039 | 1.31289 | 1.06825 | 1.00365 |
| large | Mosaic workflow | 3.36367 | 3.35858 | 2.58414 | 2.40881 |
| super | Mosaic workflow | 11.03991 | 11.04378 | 7.86575 | 7.42697 |
| medium | Bilinear sampling | 0.05160 | 0.05164 | 0.05906 | 0.01675 |
| large | Bilinear sampling | 0.19848 | 0.19152 | 0.18792 | 0.06273 |
| super | Bilinear sampling | 0.50914 | 0.50991 | 0.51874 | 0.14513 |
| medium | Nearest neighbor | 0.04618 | 0.04147 | 0.04949 | 0.01679 |
| large | Nearest neighbor | 0.16786 | 0.16870 | 0.16563 | 0.05947 |
| super | Nearest neighbor | 0.52186 | 0.52477 | 0.53030 | 0.14132 |

## Memory and work

Maximum cumulative RSS in MiB over all visits including warmup, measured
after the mosaic and after the final detector. The second peak includes
earlier allocations. Retained cache payload is reported separately.

| Cut | Through | Stock | Control | Mapping | Sample |
|---|---|---:|---:|---:|---:|
| medium | mosaic | 284.8 | 284.9 | 304.5 | 288.2 |
| medium | samples | 284.8 | 284.9 | 304.5 | 288.2 |
| large | mosaic | 457.6 | 457.6 | 457.6 | 457.6 |
| large | samples | 457.6 | 457.6 | 457.6 | 457.6 |
| super | mosaic | 699.3 | 699.3 | 792.9 | 792.8 |
| super | samples | 699.3 | 699.3 | 792.9 | 792.8 |

Per-visit counts in the sample configuration include only the mosaic.
Each new map uses parallel projection. Every image sample call reads
the current FITS data. CPU allocation counts eligible logical CPUs.

| Cut | CPU model | CPUs | Maps | Sampler calls | Partitions | Hits | Cache MiB |
|---|---|---:|---:|---:|---:|---:|---:|
| medium | AMD EPYC 9V74 80-Core Processor | 4 | 2 | 4 | 4 | 2 | 32.1 |
| large | AMD EPYC 7763 64-Core Processor | 4 | 4 | 8 | 4 | 4 | 64.3 |
| super | INTEL(R) XEON(R) PLATINUM 8573C | 4 | 8 | 24 | 4 | 16 | 128.6 |
