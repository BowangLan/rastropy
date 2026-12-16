# Time arithmetic measurements

The [protocol](METHOD.md) defines the eight balanced rounds, independent
stock control, single CPU, warmup and inclusion rules. These are ratios
of paired wall times. Values in brackets are 95% bootstrap intervals.
The two accelerated configurations use identical scopes per task.
The [corrected tutorial](SCHEDULE.md) uses a separate stock check.
The original tutorial and the rejected stock comparison have no speed
estimate. Read the [interpretation and limitations](README.md).

| Task | Astropy / current | Astropy / previous | Previous / current | Astropy / control |
|---|---:|---:|---:|---:|
| Kepler · 34,564 windows | 2.338× [2.296, 2.392] Gain | 1.629× [1.614, 1.640] Gain | 1.430× [1.412, 1.459] Gain | 1.018× [0.990, 1.030] Stable |
| Kepler · 250,798 windows | 2.322× [2.250, 2.396] Gain | 1.444× [1.411, 1.466] Gain | 1.619× [1.581, 1.635] Gain | 1.008× [0.980, 1.028] Stable |
| Kepler · 3,959,855 windows | 4.251× [4.213, 4.273] Gain | 1.788× [1.780, 1.796] Gain | 2.364× [2.362, 2.392] Gain | 1.003× [1.000, 1.007] Stable |
| Astroplan · corrected tutorial | 1.963× [1.933, 1.973] Gain | 1.918× [1.910, 1.940] Gain | 1.021× [1.010, 1.027] Inconclusive | 0.980× [0.954, 1.009] Stable |

## Median wall time in seconds

| Task | Astropy | Control | Previous | Current |
|---|---:|---:|---:|---:|
| Kepler · 34,564 windows | 0.008711 | 0.008580 | 0.005352 | 0.003720 |
| Kepler · 250,798 windows | 0.102236 | 0.101333 | 0.070815 | 0.043921 |
| Kepler · 3,959,855 windows | 1.918180 | 1.907471 | 1.066992 | 0.451152 |
| Astroplan · corrected tutorial | 10.445057 | 10.651912 | 5.437129 | 5.328101 |

## Median process CPU time in seconds

| Task | Astropy | Control | Previous | Current |
|---|---:|---:|---:|---:|
| Kepler · 34,564 windows | 0.008715 | 0.008585 | 0.005357 | 0.003724 |
| Kepler · 250,798 windows | 0.102227 | 0.101331 | 0.070820 | 0.043926 |
| Kepler · 3,959,855 windows | 1.917550 | 1.907293 | 1.066851 | 0.451107 |

## Largest process high-water mark in MiB

| Task | Astropy | Control | Previous | Current |
|---|---:|---:|---:|---:|
| Kepler · 34,564 windows | 102.5 | 102.4 | 103.6 | 102.2 |
| Kepler · 250,798 windows | 144.9 | 144.9 | 141.2 | 130.0 |
| Kepler · 3,959,855 windows | 882.8 | 882.8 | 794.3 | 583.0 |
| Astroplan · corrected tutorial | 167.1 | 167.0 | 170.3 | 170.6 |

Wall and CPU summaries use the median per worker. Median ratios can
differ from ratios of these medians. CPU times were recorded for
Kepler only. Process memory includes setup and may include checks
from previous iterations. The three Kepler prefixes overlap. The
largest discrepancy against the centered extended precision check
is reported in picoseconds. Both date words match Astropy byte for byte.

| Task | CPU | Largest difference in ps | Archive |
|---|---|---:|---|
| Kepler · 34,564 windows | Intel(R) Xeon(R) 6975P-C | 9.5923 | [medium](medium.json) |
| Kepler · 250,798 windows | AMD EPYC 7763 64-Core Processor | 9.5923 | [large](large.json) |
| Kepler · 3,959,855 windows | Intel(R) Xeon(R) 6975P-C | 9.5923 | [super](super.json) |
| Astroplan · corrected tutorial | AMD EPYC 7763 64-Core Processor | — | [adapted](adapted.json) |
