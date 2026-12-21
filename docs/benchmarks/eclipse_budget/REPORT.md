# Eclipse searches from CSV to CSV

[Overview](README.md) · [Measurement plan](METHOD.md) · [Visit clocks](visits.csv) · [Verification](verify.py)

Astropy 7.2.4 and the [Rastropy build](https://github.com/BowangLan/rastropy/tree/6bf8256b3f271dfd34c6fdd8cc30bb1ccca81f6c) processed the same
23,462 ZTF measurements. Each pass read all 64 stars. Only the initial
selection changed which reached the two period searches. Each job used
one logical CPU. The [injection experiment](../eclipse_selection/README.md)
asks how the selection changes the recovery of added signals.

## Can the seven-star budget cover all 64?

Subtract Rastropy on 64 stars from Astropy on the seven stars passing the cuts.
A positive value means minutes left over. Each row uses the totals for the
same eight groups per implementation. The two searches do different work.

| Minutes | Astropy on 7 | Rastropy on 64 | Left | 95% interval | Repeat left | Verdict |
|---|---:|---:|---:|---|---:|---|
| CPU | 41.387 | 31.375 | +10.011 | -7.725 to 24.547 | +9.946 | Inconclusive |
| Elapsed | 41.393 | 31.383 | +10.010 | -7.729 to 24.548 | +9.945 | Inconclusive |

The primary decision uses process CPU time. Elapsed totals add the eight
sequential costs, even though the runners could overlap. Both exclude
the explicit verification intervals. See the [decision rule](METHOD.md#claims-and-checks).

## Which stars would need attention?

A lead passes the post-search cuts. Neither its classification nor its
period has been confirmed. Both solvers wrote identical CSVs for each policy.

| Selection | Read | Searched | Leads | Periods | No fit | Bands delegated | Periods in those bands |
|---|---:|---:|---:|---:|---:|---:|---:|
| [Screened 7](observed-screen.csv) | 64 | 7 | 0 | 81,684,671 | 0 | 0 | 0 |
| [All 64](observed-all.csv) | 64 | 64 | 1 | 790,775,640 | 2,398 | 1 | 1,902,403 |

Per pass, each selected star has a short and a long search. A single trial
without a valid fit delegates the whole affected band to Astropy. Its cost
is included. All seven shared stars have identical results across strategies.
The linked CSVs restore the original sample order. Keep source IDs as strings.

### Leads for visual inspection

| Gaia DR2 | Passed screen | Epochs | Minutes per orbit | Depth (mag) | In window | Equal maxima |
|---|---|---:|---:|---:|---:|---:|
| `1621838406122355072` | No | 1319 | 30.0008092 | 0.16001 | 578 | 1 |

The [separate phase check](../eclipse_selection/REPORT.md#does-the-phase-predict-a-later-dip) for `1621838406122355072` used 2,975 later measurements,
with 1,129 in the predicted window. 33.98% of phase shifts matched or exceeded the dimming score.
The lead failed the 1 in 1,280 threshold. This check ran outside the timing intervals.

## How much faster is the same search?

Each ratio divides the sum of Astropy times by the sum of Rastropy times.
The repeat uses the second observations. The estimates are shown even
when repeat variation precludes a claim.

| Clock | Selection | Astropy min | Rastropy min | Ratio | 95% interval | Repeat | Decision |
|---|---|---:|---:|---:|---|---:|---|
| CPU | Screened 7 | 41.387 | 3.108 | 13.315 | 12.550 to 14.079 | 13.387 | Faster |
| CPU | All 64 | 407.467 | 31.375 | 12.987 | 12.211 to 13.528 | 12.977 | Faster |
| Elapsed | Screened 7 | 41.393 | 3.109 | 13.314 | 12.549 to 14.078 | 13.386 | Faster |
| Elapsed | All 64 | 407.529 | 31.383 | 12.986 | 12.210 to 13.526 | 12.975 | Faster |

### Did the repeats agree?

Each control divides the primary sum by its own repeat sum. Resample
whole runner batches together, 10,000 times. A comparison needs the two
control intervals to stay within 0.95 to 1.05 on that clock. The intervals
represent only the observed batch mix. All decisions use unrounded values.

| Method | CPU ratio | 95% interval | Check | Elapsed ratio | 95% interval | Check |
|---|---:|---|---|---:|---|---|
| Astropy · Screened 7 | 1.0005 | 0.9899 to 1.0127 | Pass | 1.0005 | 0.9899 to 1.0127 | Pass |
| Astropy · All 64 | 0.9994 | 0.9968 to 1.0018 | Pass | 0.9994 | 0.9968 to 1.0018 | Pass |
| Rastropy · Screened 7 | 1.0059 | 1.0014 to 1.0110 | Pass | 1.0059 | 1.0015 to 1.0110 | Pass |
| Rastropy · All 64 | 0.9986 | 0.9950 to 1.0014 | Pass | 0.9986 | 0.9950 to 1.0014 | Pass |

## What the measurements include

All times below are in **seconds**. Total includes checking the full arrays
and state. Work runs from opening the local input to closing the output,
minus those checks. Peak process memory includes imports and checks and
is the maximum across eight processes. Startup and downloads are excluded
from both clocks. [All 64 visits](visits.csv) retain order and nanoseconds.

| Method | Pass | CPU total | Checks | Work | Elapsed total | Checks | Work | Peak MiB |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Astropy · Screened 7 | Primary | 2488.428 | 5.215 | 2483.213 | 2488.790 | 5.215 | 2483.575 | 1057.0 |
| Astropy · Screened 7 | Repeat | 2487.212 | 5.255 | 2481.957 | 2487.591 | 5.262 | 2482.330 | 1057.8 |
| Astropy · All 64 | Primary | 24497.946 | 49.898 | 24448.049 | 24501.658 | 49.907 | 24451.751 | 1089.7 |
| Astropy · All 64 | Repeat | 24513.123 | 49.765 | 24463.358 | 24516.882 | 49.775 | 24467.108 | 1089.8 |
| Rastropy · Screened 7 | Primary | 191.660 | 5.162 | 186.498 | 191.701 | 5.162 | 186.538 | 1061.0 |
| Rastropy · Screened 7 | Repeat | 190.641 | 5.240 | 185.402 | 190.682 | 5.241 | 185.442 | 1059.8 |
| Rastropy · All 64 | Primary | 1931.884 | 49.356 | 1882.528 | 1932.347 | 49.364 | 1882.983 | 1092.8 |
| Rastropy · All 64 | Repeat | 1934.687 | 49.495 | 1885.192 | 1935.151 | 49.503 | 1885.648 | 1093.7 |

### Which jobs ran?

Each runner checks its input and output files, wheel, loaded native library
and reference stack. Seven groups have one star passing the screen. The
last still reads, checks and writes all eight rows. Numbers index the
original Gaia sample, starting at zero.

| Group | Source indices | CPU | Logical CPU | Raw record |
|---:|---|---|---:|---|
| [0](https://github.com/BowangLan/rastropy/actions/runs/50697080419/job/156437242798) | 1, 2, 11, 19, 27, 36, 47, 56 | Intel(R) Xeon(R) 6975P-C | 0 | [budget00.json](budget00.json) |
| [1](https://github.com/BowangLan/rastropy/actions/runs/50697080419/job/156437242813) | 3, 5, 12, 20, 28, 37, 48, 57 | AMD EPYC 9V45 96-Core Processor | 0 | [budget01.json](budget01.json) |
| [2](https://github.com/BowangLan/rastropy/actions/runs/50697080419/job/156437242810) | 4, 13, 21, 29, 33, 38, 49, 58 | AMD EPYC 7763 64-Core Processor | 0 | [budget02.json](budget02.json) |
| [3](https://github.com/BowangLan/rastropy/actions/runs/50697080419/job/156437243018) | 6, 14, 22, 30, 39, 41, 50, 59 | AMD EPYC 9V45 96-Core Processor | 0 | [budget03.json](budget03.json) |
| [4](https://github.com/BowangLan/rastropy/actions/runs/50697080419/job/156437242759) | 7, 15, 23, 31, 40, 42, 51, 60 | AMD EPYC 7763 64-Core Processor | 0 | [budget04.json](budget04.json) |
| [5](https://github.com/BowangLan/rastropy/actions/runs/50697080419/job/156437242663) | 8, 16, 24, 32, 43, 44, 53, 61 | AMD EPYC 7763 64-Core Processor | 0 | [budget05.json](budget05.json) |
| [6](https://github.com/BowangLan/rastropy/actions/runs/50697080419/job/156437242711) | 9, 17, 25, 34, 45, 52, 54, 62 | AMD EPYC 7763 64-Core Processor | 0 | [budget06.json](budget06.json) |
| [7](https://github.com/BowangLan/rastropy/actions/runs/50697080419/job/156437242760) | 0, 10, 18, 26, 35, 46, 55, 63 | AMD EPYC 7763 64-Core Processor | 0 | [budget07.json](budget07.json) |

Wheel SHA-256 `638e897f2243bb73ca781cbd08c91dd8b863a1be037f4db31d0d25aac012c529`

Native library SHA-256 `7f6a5f433ed502f2379d92b3e9a45fac083799e662bf8ad4158fe45d99785cda`
