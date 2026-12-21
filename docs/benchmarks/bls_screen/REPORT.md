# Astropy and two Rust builds on the same 33 binaries

[Overview](README.md) · [Plan](METHOD.md) · [Visit clocks](visits.csv) · [Budgets](budgets.csv) · [Audit](verify.py)

Astropy 7.2.4, [the earlier Rust implementation](https://github.com/BowangLan/rastropy/tree/282d7c7ab518daa4b544e36a3b1893454c7a4a98) and
[Rastropy with the new filter](https://github.com/BowangLan/rastropy/tree/c5ed4346bd43cd2fedd4f9b64246ef5a22886db8) searched
the same 428,950,215 trial periods per pass on public ZTF photometry.
Both primary and repeat searches agree on all recorded scientific outputs.

## What each pass cost

All times sum individual searches across five runners, one logical CPU per star.
Elapsed totals describe serial work. Peak RSS is the largest process measurement
in the pass and includes verification. CPU and elapsed times exclude verification.

| Implementation | Pass | CPU min | Elapsed min | Peak MiB |
|---|---|---:|---:|---:|
| Astropy | Primary | 197.858 | 197.880 | 892.8 |
| Astropy | Repeat | 198.392 | 198.414 | 894.0 |
| Earlier Rust | Primary | 30.306 | 30.310 | 985.1 |
| Earlier Rust | Repeat | 30.245 | 30.249 | 984.3 |
| Rastropy | Primary | 19.807 | 19.809 | 985.1 |
| Rastropy | Repeat | 19.951 | 19.953 | 984.3 |

### Where the primary CPU time went

Read includes photometry and initial cuts. Grid includes model construction.
Search includes the scope if enabled, the first maximum, mask and candidate.
The two band columns exclude grid construction. Units are seconds.

| Implementation | Read | Both grids | Short search | Long search |
|---|---:|---:|---:|---:|
| Astropy | 1.027 | 1.948 | 491.507 | 11377.019 |
| Earlier Rust | 1.035 | 1.910 | 128.120 | 1687.321 |
| Rastropy | 1.034 | 1.929 | 91.767 | 1093.690 |

## Paired estimates

Divide the baseline time by the new Rastropy time. The total ratio
answers how long the complete sample took. The median gives equal
weight to each star's ratio. The primary test uses total CPU time.
Brackets give paired 95% bootstrap intervals over the same targets
within each runner. The [rule](METHOD.md#timing-rule-and-fixed-budgets)
withholds a claim unless both repeat checks stay within [0.95, 1.05].
A withheld ratio remains available here for audit.

| Clock | Statistic | Baseline | Baseline / Rastropy | Decision |
|---|---|---|---:|---|
| CPU | Total | Astropy | 9.989 [9.651–10.364] | Faster |
| CPU | Total | Earlier Rust | 1.530 [1.500–1.563] | Faster |
| CPU | Median | Astropy | 10.143 [9.254–10.496] | Faster |
| CPU | Median | Earlier Rust | 1.527 [1.505–1.571] | Faster |
| Elapsed | Total | Astropy | 9.989 [9.651–10.364] | Faster |
| Elapsed | Total | Earlier Rust | 1.530 [1.500–1.563] | Faster |
| Elapsed | Median | Astropy | 10.143 [9.254–10.496] | Faster |
| Elapsed | Median | Earlier Rust | 1.527 [1.505–1.571] | Faster |

### Primary divided by independent repeat

| Clock | Statistic | Astropy | Earlier Rust | Rastropy |
|---|---|---:|---:|---:|
| CPU | Total | 0.9973 [0.9883–1.0052] | 1.0020 [0.9966–1.0080] | 0.9928 [0.9786–1.0060] |
| CPU | Median | 1.0011 [0.9948–1.0061] | 0.9996 [0.9987–1.0032] | 0.9995 [0.9963–1.0046] |
| Elapsed | Total | 0.9973 [0.9883–1.0052] | 1.0020 [0.9966–1.0080] | 0.9928 [0.9786–1.0060] |
| Elapsed | Median | 1.0011 [0.9948–1.0061] | 0.9996 [0.9987–1.0032] | 0.9995 [0.9962–1.0048] |

## How many complete searches fit?

Each cell gives **stars completed / first peaks matching the preferred
reference / first peaks matching Keller alone**. A match is within
one winning-band frequency step, before post-search cuts. The preferred
[reference for Table A4](../keller_sample/METHOD.md) uses more precise
periods where available. The budget replay stops at the first star
that will not fit in the remaining time. No star is reordered or skipped.

### Primary passes

| CPU minutes | Astropy | Earlier Rust | Rastropy |
|---:|---:|---:|---:|
| 5 | 0 / 0 / 0 | 5 / 0 / 0 | 7 / 1 / 1 |
| 10 | 1 / 0 / 0 | 10 / 2 / 2 | 16 / 2 / 2 |
| 15 | 2 / 0 / 0 | 15 / 2 / 2 | 25 / 4 / 4 |
| 20 | 3 / 0 / 0 | 21 / 3 / 3 | 33 / 5 / 5 |
| 30 | 4 / 0 / 0 | 32 / 5 / 5 | 33 / 5 / 5 |
| 60 | 9 / 2 / 2 | 33 / 5 / 5 | 33 / 5 / 5 |
| 120 | 20 / 2 / 2 | 33 / 5 / 5 | 33 / 5 / 5 |
| 240 | 33 / 5 / 5 | 33 / 5 / 5 | 33 / 5 / 5 |

### Independent repeats

| CPU minutes | Astropy | Earlier Rust | Rastropy |
|---:|---:|---:|---:|
| 5 | 0 / 0 / 0 | 5 / 0 / 0 | 7 / 1 / 1 |
| 10 | 1 / 0 / 0 | 10 / 2 / 2 | 16 / 2 / 2 |
| 15 | 2 / 0 / 0 | 15 / 2 / 2 | 25 / 4 / 4 |
| 20 | 3 / 0 / 0 | 21 / 3 / 3 | 33 / 5 / 5 |
| 30 | 4 / 0 / 0 | 32 / 5 / 5 | 33 / 5 / 5 |
| 60 | 9 / 2 / 2 | 33 / 5 / 5 | 33 / 5 / 5 |
| 120 | 20 / 2 / 2 | 33 / 5 / 5 | 33 / 5 / 5 |
| 240 | 33 / 5 / 5 | 33 / 5 / 5 | 33 / 5 / 5 |

## Per-star measurements

In budget order. Each timing cell shows primary / repeat CPU seconds.
The linked records contain the per-band fields, timings and output
fingerprints. [Original labels, cuts and aliases](../keller_sample/REPORT.md)
are identical in these runs.

| System | Epochs | Periods | Match | Astropy | Earlier Rust | Rastropy |
|---|---:|---:|:---:|---:|---:|---:|
| [J2036+5506](screen12.json) | 505 | 13,285,211 | No | 405.94 / 405.48 | 51.98 / 51.95 | 33.09 / 33.21 |
| [NZ_Boo](screen22.json) | 559 | 13,379,673 | No | 404.97 / 393.74 | 51.43 / 51.49 | 33.67 / 34.01 |
| [J0538+1953](screen19.json) | 215 | 13,483,935 | No | 374.83 / 374.35 | 51.17 / 50.86 | 29.14 / 28.86 |
| [J2131+4654](screen15.json) | 1042 | 13,159,013 | No | 314.40 / 319.65 | 65.19 / 65.03 | 45.84 / 43.55 |
| [J2055+4651](screen32.json) | 790 | 13,285,213 | No | 450.97 / 444.03 | 58.14 / 58.19 | 38.64 / 38.18 |
| [J1758+7642](screen06.json) | 658 | 13,034,962 | Yes | 397.36 / 391.48 | 68.75 / 68.43 | 46.15 / 46.37 |
| [J1920+2722](screen16.json) | 673 | 12,780,880 | No | 379.39 / 397.46 | 66.96 / 66.98 | 45.42 / 45.62 |
| [J2219+5628](screen13.json) | 802 | 13,201,246 | Yes | 320.04 / 329.81 | 54.20 / 54.81 | 35.85 / 35.25 |
| [J0722-1839](screen20.json) | 306 | 13,255,956 | No | 298.82 / 338.69 | 48.85 / 51.53 | 29.22 / 35.66 |
| [J1946+3203](screen30.json) | 653 | 12,885,693 | No | 326.35 / 318.51 | 57.37 / 56.56 | 35.67 / 35.66 |
| [J1844+4857](screen10.json) | 1189 | 13,265,126 | No | 343.75 / 342.03 | 62.96 / 62.54 | 45.03 / 44.32 |
| [WZ_Sge](screen26.json) | 471 | 12,718,408 | No | 377.34 / 372.95 | 67.64 / 67.82 | 42.92 / 42.85 |
| [J1356+5705](screen03.json) | 1049 | 13,611,964 | No | 336.13 / 339.51 | 57.81 / 57.44 | 39.80 / 39.64 |
| [J2048+1930](screen05.json) | 301 | 13,137,703 | No | 295.63 / 296.55 | 49.17 / 49.23 | 29.49 / 29.60 |
| [J1749+0924](screen28.json) | 292 | 12,318,294 | No | 263.86 / 263.56 | 44.58 / 44.70 | 26.01 / 25.63 |
| [J2212+5347](screen02.json) | 866 | 13,201,242 | No | 387.51 / 397.13 | 52.76 / 53.08 | 36.92 / 36.62 |
| [J1539+5027](screen27.json) | 512 | 13,421,496 | No | 426.49 / 426.39 | 52.00 / 51.99 | 33.13 / 33.23 |
| [J2029+1534](screen31.json) | 174 | 11,438,580 | No | 299.93 / 301.50 | 46.23 / 45.91 | 28.29 / 28.16 |
| [J0113+2257](screen18.json) | 342 | 12,089,349 | No | 251.11 / 252.77 | 41.86 / 41.72 | 25.81 / 25.91 |
| [J1513+7037](screen09.json) | 434 | 13,402,091 | No | 403.44 / 403.94 | 56.61 / 56.65 | 32.74 / 33.08 |
| [J1637+4917](screen00.json) | 897 | 12,740,073 | Yes | 326.16 / 327.13 | 56.89 / 56.97 | 38.23 / 38.39 |
| [J1644+2434](screen11.json) | 664 | 12,236,975 | No | 349.93 / 364.46 | 62.26 / 62.38 | 43.09 / 42.92 |
| [J0935+1619](screen21.json) | 123 | 13,528,779 | No | 340.26 / 333.40 | 46.88 / 47.24 | 29.56 / 29.75 |
| [J1724+6044](screen14.json) | 868 | 12,740,458 | Yes | 424.79 / 427.08 | 53.48 / 53.72 | 36.20 / 35.92 |
| [J1100+5210](screen08.json) | 295 | 13,528,897 | No | 264.09 / 260.44 | 44.25 / 44.10 | 27.56 / 27.35 |
| [J0609+3652](screen07.json) | 356 | 13,483,143 | No | 384.44 / 382.22 | 48.37 / 48.53 | 31.04 / 31.20 |
| [J1905+3134](screen29.json) | 749 | 12,907,521 | No | 438.06 / 428.32 | 56.52 / 55.61 | 36.11 / 36.18 |
| [J1901+5309](screen25.json) | 1674 | 13,433,326 | No | 434.16 / 424.15 | 78.98 / 74.65 | 57.19 / 62.95 |
| [J1936+3710](screen17.json) | 479 | 12,759,725 | No | 389.90 / 383.63 | 48.78 / 48.86 | 32.33 / 31.19 |
| [J0219+4623](screen01.json) | 259 | 11,816,607 | No | 312.99 / 314.92 | 53.03 / 53.06 | 33.82 / 33.63 |
| [Gaia14aae](screen24.json) | 909 | 13,234,023 | No | 393.54 / 390.25 | 53.69 / 53.27 | 37.71 / 38.04 |
| [J1747+5529](screen04.json) | 1043 | 12,887,475 | Yes | 451.73 / 448.97 | 58.30 / 57.42 | 38.70 / 40.07 |
| [OV_Boo](screen23.json) | 730 | 13,297,178 | No | 303.19 / 309.04 | 51.30 / 52.03 | 34.03 / 34.05 |

## Measurement records

Each job built both locked release wheels and checked the installations,
AVX2, FMA, the reference stack and pinned CPU. It ran a separate process
for each visit. The logs and records preserve order, build and module
hashes and timing components. Process IDs were not archived.

| Runner | CPU model | Stars | Earlier native SHA-256 prefix | Current prefix |
|---:|---|---:|---|---|
| [0](https://github.com/BowangLan/rastropy/actions/runs/50691909323/job/156420909376) | INTEL(R) XEON(R) PLATINUM 8573C | 7 | `95e9c9afcf68` | `7f6a5f433ed5` |
| [1](https://github.com/BowangLan/rastropy/actions/runs/50691909323/job/156420909098) | Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz | 7 | `95e9c9afcf68` | `7f6a5f433ed5` |
| [2](https://github.com/BowangLan/rastropy/actions/runs/50691909323/job/156420909498) | AMD EPYC 9V74 80-Core Processor | 7 | `95e9c9afcf68` | `7f6a5f433ed5` |
| [3](https://github.com/BowangLan/rastropy/actions/runs/50691909323/job/156420909362) | Intel(R) Xeon(R) 6975P-C | 6 | `95e9c9afcf68` | `7f6a5f433ed5` |
| [4](https://github.com/BowangLan/rastropy/actions/runs/50691909323/job/156420909405) | AMD EPYC 9V74 80-Core Processor | 6 | `95e9c9afcf68` | `7f6a5f433ed5` |
