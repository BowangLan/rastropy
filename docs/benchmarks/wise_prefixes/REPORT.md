# WISE review times with Astropy and Rastropy

[Study plan](METHOD.md) · [Programs and results](README.md) · [Every round](timings.csv) · [All estimates](costs.json)

The four programs wrote the same 8,989 decisions, including 1,181 alerts on 237 sources. The fits contained 81,398 boundaries. The untimed runs checked their values, baselines, masks and exact prefix arguments. Both Rastropy traces showed 17,978 native fits. All timed processes reproduced the reference hashes without tracing.

## How to read the comparisons

All times are in seconds. Each speed ratio divides the first program’s time by the second program’s time within a round. Differences subtract the second from the first. Each estimate is the median of 16 pairs. Ranges use 10,000 whole-round resamples with replacement. Dividing the two displayed medians can give a different answer.

The primary comparison changes only the fitting library in the batched program and measures the whole replay in CPU seconds. Classify covers review of the earlier measurements and decisions on new ones. Each program starts with prepared visits and includes validation, fitting, classification and output through file close. Imports, file setup, loading observations, post-run verification and tracing are outside the timed interval.

An estimate marked Withheld failed a repeat check. Inconclusive means the controls passed and the difference did not meet the declared threshold. The intervals describe this one machine. They cannot measure variation over new computers, populations or alert policies.

## Switch imports with batched review

First program **Astropy · batched**. Second program **Rastropy · batched**.

| Clock | Stage | First s | Second s | Paired ratio | Seconds saved | Verdict |
|---|---|---:|---:|---:|---:|---|
| CPU | Full replay | 9.11261 | 0.36401 | 25.43 (25.10 to 25.70) | 8.75780 (8.59905 to 8.97090) | Faster |
| CPU | Check and fit | 8.90409 | 0.15025 | 59.25 (58.38 to 60.21) | 8.75541 (8.61161 to 8.96117) | Faster |
| CPU | Classify | 0.20158 | 0.19959 | 1.02 (1.01 to 1.03) | 0.00397 (0.00160 to 0.00638) | Inconclusive |
| CPU | Write CSV | 0.01197 | 0.01210 | 1.00 (0.98 to 1.01) | -0.00004 (-0.00019 to 0.00009) | Inconclusive |
| Elapsed | Full replay | 9.11446 | 0.36405 | 25.43 (25.10 to 25.70) | 8.75960 (8.59986 to 8.97168) | Faster |
| Elapsed | Check and fit | 8.90592 | 0.15026 | 59.25 (58.38 to 60.19) | 8.75723 (8.61242 to 8.96196) | Faster |
| Elapsed | Classify | 0.20161 | 0.19960 | 1.02 (1.01 to 1.03) | 0.00395 (0.00161 to 0.00639) | Inconclusive |
| Elapsed | Write CSV | 0.01197 | 0.01210 | 1.00 (0.98 to 1.01) | -0.00004 (-0.00019 to 0.00010) | Inconclusive |

## Switch imports with individual review

First program **Astropy · individual**. Second program **Rastropy · individual**.

| Clock | Stage | First s | Second s | Paired ratio | Seconds saved | Verdict |
|---|---|---:|---:|---:|---:|---|
| CPU | Full replay | 9.43409 | 0.65438 | 14.44 (14.20 to 14.79) | 8.77300 (8.62013 to 9.01269) | Faster |
| CPU | Check and fit | 8.92065 | 0.14897 | 59.93 (58.69 to 60.93) | 8.77012 (8.60586 to 8.99027) | Faster |
| CPU | Classify | 0.49616 | 0.49247 | 1.01 (1.00 to 1.04) | 0.00542 (0.00155 to 0.02014) | Inconclusive |
| CPU | Write CSV | 0.01340 | 0.01330 | 1.01 (0.99 to 1.03) | 0.00018 (-0.00016 to 0.00039) | Inconclusive |
| Elapsed | Full replay | 9.43504 | 0.65445 | 14.44 (14.16 to 14.79) | 8.77390 (8.62262 to 9.01356) | Faster |
| Elapsed | Check and fit | 8.92155 | 0.14900 | 59.92 (58.69 to 60.92) | 8.77102 (8.60655 to 8.99115) | Faster |
| Elapsed | Classify | 0.49622 | 0.49310 | 1.01 (1.00 to 1.04) | 0.00540 (0.00159 to 0.02012) | Inconclusive |
| Elapsed | Write CSV | 0.01341 | 0.01330 | 1.01 (0.99 to 1.03) | 0.00018 (-0.00017 to 0.00039) | Inconclusive |

## Batch the review with Astropy

First program **Astropy · individual**. Second program **Astropy · batched**.

| Clock | Stage | First s | Second s | Paired ratio | Seconds saved | Verdict |
|---|---|---:|---:|---:|---:|---|
| CPU | Full replay | 9.43409 | 9.11261 | 1.03 (1.02 to 1.05) | 0.27344 (0.17338 to 0.45320) | Inconclusive |
| CPU | Check and fit | 8.92065 | 8.90409 | 1.00 (0.99 to 1.02) | -0.03431 (-0.12394 to 0.18851) | Inconclusive |
| CPU | Classify | 0.49616 | 0.20158 | 2.48 (2.42 to 2.53) | 0.29665 (0.28853 to 0.30132) | Faster |
| CPU | Write CSV | 0.01340 | 0.01197 | 1.11 (1.09 to 1.13) | 0.00133 (0.00102 to 0.00153) | Faster |
| Elapsed | Full replay | 9.43504 | 9.11446 | 1.03 (1.02 to 1.05) | 0.27430 (0.17251 to 0.45490) | Inconclusive |
| Elapsed | Check and fit | 8.92155 | 8.90592 | 1.00 (0.99 to 1.02) | -0.03348 (-0.12390 to 0.19042) | Inconclusive |
| Elapsed | Classify | 0.49622 | 0.20161 | 2.48 (2.42 to 2.53) | 0.29668 (0.28857 to 0.30134) | Faster |
| Elapsed | Write CSV | 0.01341 | 0.01197 | 1.11 (1.09 to 1.13) | 0.00133 (0.00102 to 0.00153) | Faster |

## Batch the review with Rastropy

First program **Rastropy · individual**. Second program **Rastropy · batched**.

| Clock | Stage | First s | Second s | Paired ratio | Seconds saved | Verdict |
|---|---|---:|---:|---:|---:|---|
| CPU | Full replay | 0.65438 | 0.36401 | 1.80 (1.77 to 1.82) | 0.28552 (0.28152 to 0.29873) | Faster |
| CPU | Check and fit | 0.14897 | 0.15025 | 0.99 (0.96 to 1.00) | -0.00186 (-0.00619 to 0.00038) | Inconclusive |
| CPU | Classify | 0.49247 | 0.19959 | 2.47 (2.42 to 2.50) | 0.28753 (0.28370 to 0.29850) | Faster |
| CPU | Write CSV | 0.01330 | 0.01210 | 1.11 (1.08 to 1.13) | 0.00128 (0.00092 to 0.00159) | Faster |
| Elapsed | Full replay | 0.65445 | 0.36405 | 1.80 (1.77 to 1.82) | 0.28641 (0.28158 to 0.29876) | Faster |
| Elapsed | Check and fit | 0.14900 | 0.15026 | 0.99 (0.96 to 1.00) | -0.00186 (-0.00618 to 0.00041) | Inconclusive |
| Elapsed | Classify | 0.49310 | 0.19960 | 2.47 (2.42 to 2.50) | 0.28755 (0.28372 to 0.29852) | Faster |
| Elapsed | Write CSV | 0.01330 | 0.01210 | 1.11 (1.08 to 1.13) | 0.00128 (0.00093 to 0.00160) | Faster |

## Change the import and batch the review

First program **Astropy · individual**. Second program **Rastropy · batched**.

| Clock | Stage | First s | Second s | Paired ratio | Seconds saved | Verdict |
|---|---|---:|---:|---:|---:|---|
| CPU | Full replay | 9.43409 | 0.36401 | 26.16 (25.72 to 26.51) | 9.07199 (8.89037 to 9.31567) | Faster |
| CPU | Check and fit | 8.92065 | 0.15025 | 59.03 (58.44 to 59.77) | 8.76932 (8.59853 to 8.98791) | Faster |
| CPU | Classify | 0.49616 | 0.19959 | 2.51 (2.45 to 2.57) | 0.29730 (0.29010 to 0.30415) | Faster |
| CPU | Write CSV | 0.01340 | 0.01210 | 1.11 (1.09 to 1.13) | 0.00130 (0.00106 to 0.00156) | Faster |
| Elapsed | Full replay | 9.43504 | 0.36405 | 26.17 (25.73 to 26.51) | 9.07292 (8.89139 to 9.31661) | Faster |
| Elapsed | Check and fit | 8.92155 | 0.15026 | 59.04 (58.44 to 59.78) | 8.77021 (8.59924 to 8.98881) | Faster |
| Elapsed | Classify | 0.49622 | 0.19960 | 2.51 (2.45 to 2.57) | 0.29733 (0.29039 to 0.30420) | Faster |
| Elapsed | Write CSV | 0.01341 | 0.01210 | 1.11 (1.09 to 1.13) | 0.00131 (0.00104 to 0.00156) | Faster |

## Repeat checks

Each independent repeat runs the same program in another process. The ratio of original to repeat time must have both endpoints inside [0.95, 1.05] for **both** programs in a comparison. The decision uses unrounded endpoints.

| Program | Clock | Stage | Original / repeat | Within bounds |
|---|---|---|---:|---|
| Astropy · individual | CPU | Full replay | 0.9822 (0.9666 to 1.0045) | Yes |
| Astropy · individual | CPU | Check and fit | 0.9815 (0.9657 to 1.0085) | Yes |
| Astropy · individual | CPU | Classify | 0.9876 (0.9718 to 1.0058) | Yes |
| Astropy · individual | CPU | Write CSV | 0.9896 (0.9739 to 1.0056) | Yes |
| Astropy · individual | Elapsed | Full replay | 0.9823 (0.9666 to 1.0047) | Yes |
| Astropy · individual | Elapsed | Check and fit | 0.9815 (0.9657 to 1.0087) | Yes |
| Astropy · individual | Elapsed | Classify | 0.9876 (0.9718 to 1.0058) | Yes |
| Astropy · individual | Elapsed | Write CSV | 0.9896 (0.9739 to 1.0055) | Yes |
| Rastropy · individual | CPU | Full replay | 0.9972 (0.9823 to 1.0023) | Yes |
| Rastropy · individual | CPU | Check and fit | 0.9967 (0.9724 to 1.0196) | Yes |
| Rastropy · individual | CPU | Classify | 0.9929 (0.9801 to 1.0021) | Yes |
| Rastropy · individual | CPU | Write CSV | 0.9962 (0.9722 to 1.0169) | Yes |
| Rastropy · individual | Elapsed | Full replay | 0.9972 (0.9823 to 1.0030) | Yes |
| Rastropy · individual | Elapsed | Check and fit | 0.9967 (0.9727 to 1.0199) | Yes |
| Rastropy · individual | Elapsed | Classify | 0.9929 (0.9801 to 1.0022) | Yes |
| Rastropy · individual | Elapsed | Write CSV | 0.9958 (0.9723 to 1.0162) | Yes |
| Astropy · batched | CPU | Full replay | 1.0081 (0.9888 to 1.0246) | Yes |
| Astropy · batched | CPU | Check and fit | 1.0090 (0.9895 to 1.0252) | Yes |
| Astropy · batched | CPU | Classify | 0.9935 (0.9764 to 1.0328) | Yes |
| Astropy · batched | CPU | Write CSV | 1.0121 (0.9857 to 1.0339) | Yes |
| Astropy · batched | Elapsed | Full replay | 1.0080 (0.9888 to 1.0246) | Yes |
| Astropy · batched | Elapsed | Check and fit | 1.0089 (0.9895 to 1.0252) | Yes |
| Astropy · batched | Elapsed | Classify | 0.9935 (0.9764 to 1.0328) | Yes |
| Astropy · batched | Elapsed | Write CSV | 1.0125 (0.9857 to 1.0339) | Yes |
| Rastropy · batched | CPU | Full replay | 1.0054 (0.9969 to 1.0139) | Yes |
| Rastropy · batched | CPU | Check and fit | 1.0000 (0.9821 to 1.0305) | Yes |
| Rastropy · batched | CPU | Classify | 1.0070 (0.9979 to 1.0215) | Yes |
| Rastropy · batched | CPU | Write CSV | 1.0296 (1.0005 to 1.0371) | Yes |
| Rastropy · batched | Elapsed | Full replay | 1.0053 (0.9970 to 1.0139) | Yes |
| Rastropy · batched | Elapsed | Check and fit | 1.0000 (0.9821 to 1.0307) | Yes |
| Rastropy · batched | Elapsed | Classify | 1.0070 (0.9977 to 1.0215) | Yes |
| Rastropy · batched | Elapsed | Write CSV | 1.0290 (1.0006 to 1.0372) | Yes |

## Process memory

Peak resident memory includes the interpreter, visit data and imports. All 16 rounds contribute. Each median describes the process peaks.

| Program | Median MiB | Maximum MiB |
|---|---:|---:|
| `astropy` | 86.18 | 86.18 |
| `direct` | 96.53 | 96.65 |
| `astropy_batch` | 88.80 | 89.29 |
| `direct_batch` | 97.24 | 97.38 |
| `astropy_repeat` | 86.28 | 86.35 |
| `direct_repeat` | 96.36 | 96.45 |
| `astropy_batch_repeat` | 88.84 | 89.33 |
| `direct_batch_repeat` | 97.15 | 97.45 |

## Reproducibility

The [recorded job](https://github.com/BowangLan/rastropy/actions/runs/50856332823) ran on one logical CPU of a AMD EPYC 9V74 80-Core Processor at [`64a38c4`](https://github.com/BowangLan/rastropy/tree/64a38c480e573a067e15925a754838ec97853cf7). It used CPython 3.12.16, Astropy 7.2.4, NumPy 2.5.5 and the [public Linux wheel](../../releases/preview-20261221-c4cadf2/builds.json). The [setup failure](ATTEMPTS.md) occurred before any worker started.

[Artifact hashes](record.json) · [Process journal](journal.jsonl) · [Earlier-visit fits](../wise_history/evidence/edges.json.xz) · [Decisions](../wise_history/evidence/astropy.csv)

Both reference files exactly match the original experiment. Only these identical answer files are shared. All 140 processes were new. The four untimed checks and eight warm-ups are excluded from the 128 scored measurements. The journal includes all of them.
