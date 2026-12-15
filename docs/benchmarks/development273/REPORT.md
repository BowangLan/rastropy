# ZTF variability from a local survey tile

Measured revision `0cca65223734c444aef3a16bd7525cab6d3a47a5` on logical CPU 1.
Python 3.12.16, Astropy 7.2.4, NumPy 2.5.5, PyArrow 23.0.0.

Each prefix includes the smaller prefixes. Each arm ran in a fresh process.
All recorded scientific digests agreed within each size, including round zero.
No worker reported a warning. Each accelerated worker reported one Rust grouping
and one Rust call for each of the three aggregates.

| Size | Objects read | Visits read | Visits kept | Masked in kept | Groups | Selected |
|---|---:|---:|---:|---:|---:|---:|
| medium | 4,096 | 91,990 | 79,349 | 8,991 | 930 | 517 |
| large | 24,576 | 437,407 | 359,256 | 51,119 | 5,549 | 2,679 |
| super | 131,072 | 2,483,883 | 2,065,706 | 388,118 | 28,577 | 14,367 |

A and B are independent stock runs. C uses Rastropy. Times are medians in
seconds for rounds 1–9. Ratios show paired 95% bootstrap intervals. A/B
must stay inside [0.95, 1.05]. Decisions use unrounded values. Only the
first clock measures the complete task. See the [method](METHOD.md).

## Local file to selection

| Size | A (s) | B (s) | C (s) | A/B | A/C speedup | Decision |
|---|---:|---:|---:|---:|---:|---|
| medium | 5.80616 | 5.54016 | 1.03282 | 1.0480 [0.9752, 1.1391] | 5.62 [5.04, 6.24] | inconclusive |
| large | 33.39505 | 33.85377 | 1.31031 | 0.9864 [0.9347, 1.0670] | 25.49 [19.72, 29.01] | inconclusive |
| super | 159.91000 | 167.31556 | 2.63018 | 0.9557 [0.9229, 1.0495] | 60.80 [45.27, 68.28] | inconclusive |

## Loaded table to selection

| Size | A (s) | B (s) | C (s) | A/B | A/C speedup | Decision |
|---|---:|---:|---:|---:|---:|---|
| medium | 5.09050 | 4.79666 | 0.01771 | 1.0613 [0.9860, 1.1229] | 287.46 [249.50, 320.02] | inconclusive |
| large | 32.61301 | 32.72038 | 0.04103 | 0.9967 [0.9502, 1.0669] | 794.87 [522.82, 868.62] | inconclusive |
| super | 158.16320 | 165.72577 | 0.42744 | 0.9544 [0.9260, 1.0516] | 370.03 [255.62, 505.41] | inconclusive |

## Three group callbacks

| Size | A (s) | B (s) | C (s) | A/B | A/C speedup | Decision |
|---|---:|---:|---:|---:|---:|---|
| medium | 5.05082 | 4.75089 | 0.01068 | 1.0631 [0.9836, 1.1203] | 473.02 [419.63, 519.26] | inconclusive |
| large | 32.35829 | 32.45867 | 0.02486 | 0.9969 [0.9505, 1.0655] | 1301.78 [707.43, 1385.30] | inconclusive |
| super | 156.02382 | 163.13422 | 0.12346 | 0.9564 [0.9262, 1.0520] | 1263.73 [1239.90, 1366.71] | inconclusive |

## Time before grouping

The first column of times is the median of the within-run differences
between elapsed and catalog time in C. It includes scope entry, local
reading, filtering and building the table. The budget divides the observed
A median by 100, without any adjustment for measurement uncertainty.

| Size | C before grouping (s) | Entire budget at 100× (s) |
|---|---:|---:|
| medium | 1.01770 | 0.05806 |
| large | 1.26873 | 0.33395 |
| super | 2.07570 | 1.59910 |

## Resource use

Median process CPU seconds for the primary interval and maximum worker
RSS in MiB through scope exit, excluding round zero. RSS includes imports
and other interpreter state. It measures the process high water mark.

| Size | A CPU | B CPU | C CPU | A MiB | B MiB | C MiB |
|---|---:|---:|---:|---:|---:|---:|
| medium | 5.764 | 5.528 | 1.032 | 187.566 | 187.570 | 191.250 |
| large | 33.084 | 33.200 | 1.264 | 219.820 | 219.816 | 222.387 |
| super | 159.571 | 166.843 | 2.604 | 368.469 | 361.977 | 369.246 |
