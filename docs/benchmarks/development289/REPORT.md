# Two-distance posterior measurements

Revision `ac5563dd2fc2c00a857715f9e856058a0d292395`. Wall times in seconds are medians
of eight rounds on one logical CPU. Ratios are paired medians and
percentile 95% bootstrap intervals. Stock and control use the original
packages. Previous and current use the same release wheel. Current
adds the lens posterior scope. See the [protocol](METHOD.md) for
timing boundaries and workloads.

## Complete operations

| Workload | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---|---|---|---|---|
| Three-lens notebook | 186.11943 | 182.68718 | 23.85336 | 15.55360 | 11.917× [11.627, 12.175] | 1.529× [1.519, 1.547] | 1.009× [0.996, 1.046] | Faster | Faster |
| J1206 · 67,570 samples | 0.44568 | 0.43642 | 0.11990 | 0.09023 | 4.924× [4.814, 5.003] | 1.329× [1.304, 1.353] | 1.017× [1.001, 1.037] | Faster | Faster |
| RXJ1131 · 500,000 samples | 0.58166 | 0.57173 | 0.32578 | 0.18791 | 2.986× [2.941, 3.144] | 1.726× [1.636, 1.759] | 1.007× [0.970, 1.049] | Faster | Faster |
| PG 1115 · 3,626,960 samples | 3.68964 | 3.69296 | 3.35449 | 1.90224 | 1.938× [1.913, 1.989] | 1.765× [1.744, 1.809] | 0.995× [0.978, 1.016] | Faster | Faster |

## Sampling or grid computation

The notebook row covers its sampling cell. The three observed systems
include the KDE fit, cosmology construction, distances, 32 queries and
scope exit. File parsing is excluded. These times use the same visits.

| Workload | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---|---|---|---|---|
| Three-lens notebook | 185.99816 | 182.56562 | 23.72307 | 15.42494 | 12.013× [11.715, 12.269] | 1.534× [1.524, 1.552] | 1.009× [0.996, 1.046] | Faster | Faster |
| J1206 · 67,570 samples | 0.40698 | 0.39750 | 0.07619 | 0.04094 | 9.900× [9.621, 10.061] | 1.858× [1.820, 1.902] | 1.018× [1.003, 1.041] | Faster | Faster |
| RXJ1131 · 500,000 samples | 0.51352 | 0.50658 | 0.25407 | 0.11632 | 4.278× [4.095, 4.476] | 2.176× [2.095, 2.262] | 1.013× [0.969, 1.055] | Unstable control | Unstable control |
| PG 1115 · 3,626,960 samples | 3.11127 | 3.14965 | 2.82531 | 1.33387 | 2.317× [2.280, 2.400] | 2.097× [2.071, 2.143] | 0.990× [0.959, 1.013] | Faster | Faster |

## Peak memory

Peak worker RSS in MiB including validation and the unscored audit.
The systems and hosts differ. Compare within each row.

| Workload | CPU | Stock | Control | Previous | Current |
|---|---|---:|---:|---:|---:|
| Three-lens notebook | AMD EPYC 9V74 80-Core Processor | 342.7 | 342.5 | 338.9 | 339.9 |
| J1206 · 67,570 samples | INTEL(R) XEON(R) PLATINUM 8573C | 245.1 | 246.1 | 247.4 | 249.0 |
| RXJ1131 · 500,000 samples | AMD EPYC 9V45 96-Core Processor | 274.4 | 274.3 | 278.8 | 278.3 |
| PG 1115 · 3,626,960 samples | Intel(R) Xeon(R) 6973P-C | 491.8 | 489.6 | 497.0 | 500.0 |

## Independent numerical check

Largest absolute differences across 32 predictions versus [direct
integration and an extended-precision density sum](science.py). The
accelerated output must separately match the stock observations exactly.

| Lens | H0 | Deflector distance (Mpc) | Time-delay distance (Mpc) | Log density |
|---|---:|---:|---:|---:|
| J1206 · 67,570 samples | 0 | 2.2737e-12 | 2.0009e-11 | 1.1013e-13 |
| RXJ1131 · 500,000 samples | 0 | 7.1623e-12 | 4.1837e-11 | 7.5318e-13 |
| PG 1115 · 3,626,960 samples | 0 | 4.2064e-12 | 1.0004e-11 | 4.281e-13 |
