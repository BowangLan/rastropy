# FITS catalog timing estimates

The first two sizes use SDSS. The third uses ZTF. Each number is a median
in seconds, a ratio of medians or a paired 95% bootstrap interval.
A/A compares identical Astropy calls. Each row uses six balanced rounds.

| Case | Astropy | Second Astropy | Rastropy | Speed ratio | Interval | A/A | A/A interval |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Read names, 131,072 rows | 0.11408 | 0.12171 | 0.01026 | 11.12× | 10.041–11.442 | 0.93733 | 0.691–1.068 |
| Edit and save, 131,072 rows | 0.22956 | 0.23395 | 0.04741 | 4.84× | 4.189–5.174 | 0.98121 | 0.923–1.027 |
| Read numbers, 131,072 rows | 0.13644 | 0.14131 | 0.02725 | 5.01× | 4.708–5.341 | 0.96550 | 0.847–0.995 |
| Read names, 546,856 rows | 0.50663 | 0.52968 | 0.04884 | 10.37× | 9.445–11.490 | 0.95649 | 0.860–1.113 |
| Edit and save, 546,856 rows | 1.40557 | 1.36090 | 0.52063 | 2.70× | 2.395–2.859 | 1.03282 | 0.956–1.221 |
| Read numbers, 546,856 rows | 0.54681 | 0.53102 | 0.09860 | 5.55× | 5.277–5.894 | 1.02975 | 0.988–1.099 |
| Read names, 2,475,295 rows | 4.58616 | 4.39937 | 0.08725 | 52.56× | 27.728–86.846 | 1.04246 | 0.876–1.439 |
| Edit and save, 2,475,295 rows | 7.92057 | 7.63440 | 0.53091 | 14.92× | 12.950–17.595 | 1.03749 | 0.831–1.138 |
| Read numbers, 2,475,295 rows | 2.49382 | 2.62527 | 0.51254 | 4.87× | 4.428–5.333 | 0.94993 | 0.938–1.008 |

## CPU times and memory

High-water RSS includes setup and every role in each process.
It cannot establish a memory reduction for an individual implementation.

| Case | Astropy CPU | Second Astropy CPU | Rastropy CPU | Max RSS, MiB | Exploratory result | Stable A/A interval | Clears 100× screen |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- |
| Read names, 131,072 rows | 0.11100 | 0.12096 | 0.01026 | 74.6 | inconclusive | no | no |
| Edit and save, 131,072 rows | 0.22939 | 0.23382 | 0.04743 | 74.8 | faster | no | no |
| Read numbers, 131,072 rows | 0.13634 | 0.14129 | 0.02722 | 54.1 | faster | no | no |
| Read names, 546,856 rows | 0.50634 | 0.52885 | 0.04852 | 268.0 | faster | no | no |
| Edit and save, 546,856 rows | 1.38330 | 1.36002 | 0.51729 | 269.4 | faster | no | no |
| Read numbers, 546,856 rows | 0.53387 | 0.53098 | 0.09845 | 94.7 | faster | no | no |
| Read names, 2,475,295 rows | 4.27452 | 4.31153 | 0.07171 | 593.5 | faster | no | no |
| Edit and save, 2,475,295 rows | 7.88459 | 7.61817 | 0.52685 | 593.7 | faster | no | no |
| Read numbers, 2,475,295 rows | 2.47741 | 2.58667 | 0.50357 | 282.0 | inconclusive | no | no |

## NumPy and the scoped reader

Each row uses six alternating pairs after the primary comparison. The ratio divides
NumPy time by scoped time. Ratios below one favor NumPy. See the
[report](REPORT.md) for cache behavior.

| Input | NumPy | Scoped Rust | Ratio | 95% interval | NumPy CPU | Rust CPU |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| medium | 0.02762 | 0.00773 | 3.575× | 3.343–3.998 | 0.02734 | 0.00774 |
| large | 0.13622 | 0.05285 | 2.577× | 2.270–3.059 | 0.13292 | 0.05137 |
| super | 0.78244 | 0.05678 | 13.780× | 11.819–16.774 | 0.77856 | 0.05681 |

## Supplementary checks on the Fermi catalog

All three estimates are inconclusive. Times include opening the file.
The Gammapy case includes creating the catalog and extracting Cartesian positions.

| Case | Astropy | Control | Scoped | Ratio | 95% interval | A/A | A/A interval |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| gammapy | 0.21853 | 0.20760 | 0.22148 | 0.987× | 0.898–1.146 | 1.053 | 0.970–1.152 |
| bytes | 0.12042 | 0.12630 | 0.12559 | 0.959× | 0.863–1.067 | 0.953 | 0.600–1.128 |
| unicode | 0.19876 | 0.22131 | 0.13382 | 1.485× | 1.346–1.613 | 0.898 | 0.859–0.959 |
