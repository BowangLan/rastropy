# Numeric FITS column measurements

Times include the work specified in the [protocol](METHOD.md).
Each row uses 12 paired rounds. A and B are independent calls to stock
Astropy in the same process. Medians are in milliseconds. Ratios are
paired medians with 95% percentile bootstrap intervals.

| Job | Kepler quarters | H.E.S.S. files | Process peak MiB |
|---|---:|---:|---:|
| [medium](medium.json) | 2 | 4 | 78.0 |
| [large](large.json) | 5 | 32 | 78.8 |
| [super](super.json) | 17 | 105 | 86.3 |

## Kepler FITS to ECSV

C accelerates segmentation. D adds the column scope during input.

### Wall time

| Tier | A | B | C | D | A/B control |
|---|---:|---:|---:|---:|---:|
| medium | 357.752 | 356.876 | 13.403 | 9.360 | 1.002× [1.000, 1.004] |
| large | 1,946.453 | 1,946.886 | 31.486 | 20.964 | 1.001× [0.999, 1.002] |
| super | 17,846.100 | 17,860.558 | 108.983 | 70.459 | 0.999× [0.997, 1.001] |

| Tier | A/D | A/C | C/D |
|---|---:|---:|---:|
| medium | 38.156× [37.056, 40.008] Faster | 26.763× [26.279, 27.454] Faster | 1.422× [1.389, 1.505] Faster |
| large | 92.795× [92.665, 94.226] Faster | 61.786× [61.376, 62.192] Faster | 1.511× [1.503, 1.533] Faster |
| super | 253.082× [244.466, 255.414] Clears 100× | 163.903× [162.861, 164.737] Clears 100× | 1.538× [1.491, 1.571] Faster |

### Process CPU time

| Tier | A | B | C | D | A/B control |
|---|---:|---:|---:|---:|---:|
| medium | 357.708 | 356.825 | 13.403 | 9.360 | 1.002× [1.000, 1.004] |
| large | 1,946.303 | 1,946.713 | 31.481 | 20.964 | 1.001× [0.999, 1.002] |
| super | 17,842.503 | 17,855.522 | 108.982 | 70.451 | 0.999× [0.997, 1.002] |

| Tier | A/D | A/C | C/D |
|---|---:|---:|---:|
| medium | 38.151× [37.050, 40.002] Faster | 26.760× [26.276, 27.452] Faster | 1.422× [1.389, 1.505] Faster |
| large | 92.787× [92.644, 94.219] Faster | 61.761× [61.342, 62.188] Faster | 1.511× [1.503, 1.533] Faster |
| super | 253.030× [245.293, 255.396] Clears 100× | 163.890× [162.849, 164.678] Clears 100× | 1.538× [1.501, 1.571] Faster |

## Kepler reading and normalization

A, B and C use stock reading. D uses the column scope.

### Wall time

| Tier | A | B | C | D | A/B control |
|---|---:|---:|---:|---:|---:|
| medium | 9.818 | 9.615 | 10.075 | 6.073 | 1.030× [0.991, 1.060] |
| large | 22.798 | 22.724 | 22.883 | 12.408 | 0.999× [0.994, 1.006] |
| super | 78.852 | 78.842 | 79.337 | 41.041 | 1.002× [0.991, 1.018] |

| Tier | A/D | A/C | C/D |
|---|---:|---:|---:|
| medium | 1.587× [1.552, 1.838] Unstable control | 0.973× [0.935, 1.081] Unstable control | 1.662× [1.602, 1.803] Unstable control |
| large | 1.832× [1.816, 1.921] Faster | 0.992× [0.978, 1.023] Inconclusive | 1.861× [1.841, 1.902] Faster |
| super | 1.924× [1.885, 1.966] Faster | 0.997× [0.972, 1.025] Inconclusive | 1.920× [1.892, 1.977] Faster |

### Process CPU time

| Tier | A | B | C | D | A/B control |
|---|---:|---:|---:|---:|---:|
| medium | 9.820 | 9.616 | 10.076 | 6.073 | 1.031× [0.991, 1.060] |
| large | 22.799 | 22.724 | 22.879 | 12.404 | 0.999× [0.994, 1.006] |
| super | 78.848 | 78.842 | 79.337 | 41.037 | 1.002× [0.991, 1.018] |

| Tier | A/D | A/C | C/D |
|---|---:|---:|---:|
| medium | 1.587× [1.552, 1.837] Unstable control | 0.973× [0.935, 1.081] Unstable control | 1.662× [1.601, 1.803] Unstable control |
| large | 1.832× [1.817, 1.922] Faster | 0.992× [0.978, 1.023] Inconclusive | 1.861× [1.840, 1.902] Faster |
| super | 1.924× [1.885, 1.966] Faster | 0.998× [0.972, 1.025] Inconclusive | 1.920× [1.893, 1.977] Faster |

## H.E.S.S. file audit

C uses only the column scope. D uses the combined FITS scope.

### Wall time

| Tier | A | B | C | D | A/B control |
|---|---:|---:|---:|---:|---:|
| medium | 68.032 | 67.720 | 57.966 | 56.964 | 1.007× [1.003, 1.008] |
| large | 584.374 | 583.915 | 505.758 | 496.818 | 1.001× [0.997, 1.013] |
| super | 1,814.468 | 1,819.270 | 1,564.173 | 1,528.806 | 0.995× [0.992, 1.003] |

| Tier | A/D | A/C | C/D |
|---|---:|---:|---:|
| medium | 1.192× [1.188, 1.198] Faster | 1.172× [1.165, 1.178] Faster | 1.017× [1.011, 1.027] Inconclusive |
| large | 1.176× [1.173, 1.207] Faster | 1.154× [1.150, 1.171] Faster | 1.018× [1.016, 1.024] Inconclusive |
| super | 1.184× [1.176, 1.200] Faster | 1.160× [1.154, 1.171] Faster | 1.025× [1.010, 1.027] Inconclusive |

### Process CPU time

| Tier | A | B | C | D | A/B control |
|---|---:|---:|---:|---:|---:|
| medium | 68.019 | 67.704 | 57.967 | 56.955 | 1.007× [1.003, 1.008] |
| large | 584.343 | 583.876 | 505.704 | 496.766 | 1.000× [0.995, 1.013] |
| super | 1,814.345 | 1,819.131 | 1,564.059 | 1,528.700 | 0.995× [0.992, 1.003] |

| Tier | A/D | A/C | C/D |
|---|---:|---:|---:|
| medium | 1.192× [1.188, 1.198] Faster | 1.172× [1.165, 1.178] Faster | 1.018× [1.011, 1.027] Inconclusive |
| large | 1.176× [1.173, 1.202] Faster | 1.154× [1.150, 1.167] Faster | 1.018× [1.016, 1.024] Inconclusive |
| super | 1.184× [1.176, 1.200] Faster | 1.160× [1.154, 1.171] Faster | 1.025× [1.010, 1.027] Inconclusive |
