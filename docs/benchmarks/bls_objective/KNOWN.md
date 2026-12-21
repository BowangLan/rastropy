# How does depth signal-to-noise perform on 33 ZTF binaries?

[Study plan](METHOD.md) · [Every published period](periods.csv) · [198 timings](known-visits.csv) · [Fingerprints](known-digests.json)

The default likelihood score recovered **5 of 15** periods.
Depth signal-to-noise (SNR) recovered **6 of 15** on the same
grids. Both implementations agreed for each objective. These labels
were known before the experiment. This is a comparison on a selected
sample and cannot estimate the yield of a blind search.

## What changed with the score?

Of the 15 in-range Table 1 systems, **5 matched with both**,
0 with the first choice alone, 1 with the second alone and
9 with neither. Across all 33 binaries, 12 first-peak periods
changed, 1 switched bands, 12 masks changed and
6 post-search decisions changed.

A direct match uses the first global maximum within one frequency
step, before any cuts. Other ties count additional systems with a
different equal maximum in range. Half and quarter refer to the
published period and can overlap the other-tie count.

| Label sample | Fit | Stars | Direct | Other tie | Half | Quarter | Miss |
|---|---|---:|---:|---:|---:|---:|---:|
| Table 1, in range | Likelihood | 15 | 5 | 4 | 0 | 0 | 10 |
| Table 1, in range | Depth SNR | 15 | 6 | 4 | 0 | 0 | 9 |
| Table 1, all | Likelihood | 18 | 5 | 4 | 0 | 0 | 13 |
| Table 1, all | Depth SNR | 18 | 6 | 4 | 0 | 0 | 12 |
| A3, Keller | Likelihood | 9 | 0 | 0 | 0 | 0 | 9 |
| A3, Keller | Depth SNR | 9 | 0 | 0 | 0 | 0 | 9 |
| A3, Burdge | Likelihood | 3 | 1 | 0 | 1 | 0 | 1 |
| A3, Burdge | Depth SNR | 3 | 2 | 0 | 1 | 0 | 0 |
| A4, Keller | Likelihood | 6 | 0 | 0 | 0 | 0 | 6 |
| A4, Keller | Depth SNR | 6 | 0 | 0 | 0 | 0 | 6 |
| A4, Burdge | Likelihood | 6 | 0 | 0 | 0 | 0 | 6 |
| A4, Burdge | Depth SNR | 6 | 0 | 0 | 1 | 0 | 5 |
| All, preferred | Likelihood | 33 | 5 | 4 | 0 | 0 | 28 |
| All, preferred | Depth SNR | 33 | 6 | 4 | 1 | 0 | 26 |
| All, Keller | Likelihood | 33 | 5 | 4 | 0 | 0 | 28 |
| All, Keller | Depth SNR | 33 | 6 | 4 | 0 | 0 | 27 |
| All with Burdge | Likelihood | 9 | 1 | 0 | 1 | 0 | 7 |
| All with Burdge | Depth SNR | 9 | 2 | 0 | 2 | 0 | 5 |

Subgroups overlap. Miss excludes recognized half and quarter periods.
Preferred labels use Keller on Table 1 and A3, Burdge orbital periods on
A4. Alternative labels never change a fit or the primary denominator.

### What if we applied the search cuts?

The first two counts describe stars passing each cut independently.
The final columns count direct matches surviving the indicated cuts.
The fit ran on every system.

| Label sample | Fit | Initial screen | Post-search cuts | Direct and post | Direct and both |
|---|---|---:|---:|---:|---:|
| Table 1, in range | Likelihood | 13 | 14 | 5 | 4 |
| Table 1, in range | Depth SNR | 13 | 15 | 6 | 4 |
| All, preferred | Likelihood | 29 | 25 | 5 | 4 |
| All, preferred | Depth SNR | 29 | 31 | 6 | 4 |

## Every binary

Days are rounded for display. The calculations use unrounded frequencies.
A changed mask means a different set of observations in the winning
`transit_mask`, even if the total count looks the same. A minus sign
on a Table 1 row marks a period outside the nominal search range.

| System | Table | Reference | Likelihood | Outcome | Depth SNR | Outcome | Mask changed |
|---|---|---:|---:|---|---:|---|---|
| J1637+4917 | 1 | 0.042707690 | 0.042707693 | Match | 0.042707693 | Match | No |
| J0219+4623 | 1 | 0.058322480 | 0.058322564 | Other tie | 0.058322564 | Other tie | No |
| J2212+5347 | 1 | 0.058338980 | 0.058339034 | Miss | 0.058339034 | Miss | No |
| J1356+5705 | 1 | 0.063839600 | 0.031919861 | Miss | 0.031919861 | Miss | No |
| J1747+5529 | 1 | 0.063881270 | 0.063881262 | Match | 0.063881262 | Match | No |
| J2048+1930 | 1 | 0.064860740 | 0.064861220 | Miss | 0.064861220 | Miss | No |
| J1758+7642 | 1 | 0.065666670 | 0.065666696 | Match | 0.065666696 | Match | No |
| J0609+3652 | 1 | 0.066044910 | 0.066045098 | Other tie | 0.066045098 | Other tie | No |
| J1100+5210 | 1 | 0.066881960 | 0.066882160 | Other tie | 0.066882160 | Other tie | No |
| J1513+7037 | 1 | 0.068823750 | 0.010398512 | Miss | 0.068823772 | Match | Yes |
| J1844+4857 | 1 | 0.072669280 | 0.072669478 | Miss | 0.072669478 | Miss | No |
| J1644+2434 | 1 | 0.080105330 | 0.080105770 | Other tie | 0.080105770 | Other tie | No |
| J2036+5506 | 1 | 0.081559100 | 0.081559250 | Miss | 0.081559250 | Miss | No |
| J2219+5628 | 1 | 0.087955220 | 0.087955228 | Match | 0.087955228 | Match | No |
| J1724+6044 | 1 | 0.088729020 | 0.088729059 | Match | 0.088729059 | Match | No |
| J2131+4654 | 1 − | 0.129968110 | 0.064983726 | Miss | 0.064984467 | Miss | Yes |
| J1920+2722 | 1 − | 0.149368000 | 0.074684835 | Miss | 0.074684835 | Miss | No |
| J1936+3710 | 1 − | 0.238349940 | 0.092449663 | Miss | 0.092449663 | Miss | No |
| J0113+2257 | A3 | 0.093370000 | 0.093373182 | Miss | 0.093372955 | Miss | Yes |
| J0538+1953 | A3 | 0.010030000 | 0.010080805 | Miss | 0.010030131 | Miss | Yes |
| J0722-1839 | A3 | 0.016460000 | 0.008232344 | Miss | 0.008232344 | Miss | No |
| J0935+1619 | A3 | 0.064050000 | 0.064047020 | Miss | 0.064046383 | Miss | Yes |
| NZ_Boo | A3 | 0.058910000 | 0.058909469 | Miss | 0.058909469 | Miss | No |
| OV_Boo | A3 | 0.046260000 | 0.046258339 | Miss | 0.046258339 | Miss | No |
| Gaia14aae | A3 | 0.034520000 | 0.034519560 | Miss | 0.034519560 | Miss | No |
| J1901+5309 | A3 | 0.028200000 | 0.028195696 | Miss | 0.028195702 | Miss | Yes |
| WZ_Sge | A3 | 0.028340000 | 0.028343848 | Miss | 0.028343848 | Miss | No |
| J1539+5027 | A4 | 0.004800828 | 0.004800823 | Miss | 0.004800821 | Miss | Yes |
| J1749+0924 | A4 | 0.018356874 | 0.010572377 | Miss | 0.013717318 | Miss | Yes |
| J1905+3134 | A4 | 0.011946347 | 0.012091076 | Miss | 0.011946360 | Miss | Yes |
| J1946+3203 | A4 | 0.023308118 | 0.011654056 | Miss | 0.011654068 | Miss | Yes |
| J2029+1534 | A4 | 0.014491395 | 0.010080935 | Miss | 0.007245700 | Half | Yes |
| J2055+4651 | A4 | 0.039130441 | 0.019565189 | Miss | 0.039130381 | Miss | Yes |

## What did we time?

**Depth SNR only**, with unit weights in all three implementations.
The likelihood outcomes are from the [earlier search](../keller_sample/README.md).
We require the same ordered photometry, input state, trial arrays,
duration grid and no-fit positions. The objectives can maximize
different scores at different phases. Neither is a speed optimization
of the other. We refitted the full grid with SNR.

The clock runs during input, preparation, grid construction, both public
calls, first peak selection and post-search cuts. It includes scope entry
and exit. It excludes import, startup, evaluation of published labels,
hashing, extra tied peaks and downloads. We resample whole targets
within each of the five hosts 10,000 times with seed 3832026. The
intervals describe changes of target mix within these hosts.

## What each pass cost

All times sum individual searches across five runners, one logical CPU per star.
Elapsed totals describe serial work. Peak RSS is the largest process measurement
in the pass and includes verification. CPU and elapsed times exclude verification.

| Implementation | Pass | CPU min | Elapsed min | Peak MiB |
|---|---|---:|---:|---:|
| Astropy | Primary | 355.554 | 355.586 | 1056.0 |
| Astropy | Repeat | 355.995 | 356.028 | 1056.7 |
| Earlier Rust | Primary | 31.443 | 31.448 | 1069.6 |
| Earlier Rust | Repeat | 31.497 | 31.502 | 1069.7 |
| Rastropy | Primary | 19.036 | 19.039 | 1069.7 |
| Rastropy | Repeat | 19.027 | 19.030 | 1069.7 |

### Where the primary CPU time went

Read includes photometry and initial cuts. Grid includes model construction.
Search includes the scope if enabled, the first maximum, mask and candidate.
The two band columns exclude grid construction. Units are seconds.

| Implementation | Read | Both grids | Short search | Long search |
|---|---:|---:|---:|---:|
| Astropy | 0.995 | 1.794 | 679.021 | 20651.415 |
| Earlier Rust | 1.020 | 1.850 | 136.993 | 1746.742 |
| Rastropy | 1.013 | 1.768 | 89.583 | 1049.802 |

## Paired estimates

Divide the baseline time by the new Rastropy time. The total ratio
answers how long the complete sample took. The median gives equal
weight to each star's ratio. The primary test uses total CPU time.
Brackets give paired 95% bootstrap intervals over the same targets
within each runner. The [rule](../bls_screen/METHOD.md#timing-rule-and-fixed-budgets)
withholds a claim unless both repeat checks stay within [0.95, 1.05].
A withheld ratio remains available here for audit.

| Clock | Statistic | Baseline | Baseline / Rastropy | Decision |
|---|---|---|---:|---|
| CPU | Total | Astropy | 18.678 [18.009–19.396] | Faster |
| CPU | Total | Earlier Rust | 1.652 [1.615–1.690] | Faster |
| CPU | Median | Astropy | 19.270 [18.040–19.782] | Faster |
| CPU | Median | Earlier Rust | 1.681 [1.612–1.716] | Faster |
| Elapsed | Total | Astropy | 18.677 [18.007–19.394] | Faster |
| Elapsed | Total | Earlier Rust | 1.652 [1.615–1.690] | Faster |
| Elapsed | Median | Astropy | 19.269 [18.039–19.780] | Faster |
| Elapsed | Median | Earlier Rust | 1.681 [1.612–1.716] | Faster |

### Primary divided by independent repeat

| Clock | Statistic | Astropy | Earlier Rust | Rastropy |
|---|---|---:|---:|---:|
| CPU | Total | 0.9988 [0.9945–1.0031] | 0.9983 [0.9962–1.0005] | 1.0005 [0.9960–1.0051] |
| CPU | Median | 1.0003 [0.9969–1.0014] | 0.9979 [0.9966–0.9999] | 0.9997 [0.9956–1.0026] |
| Elapsed | Total | 0.9988 [0.9945–1.0031] | 0.9983 [0.9962–1.0005] | 1.0005 [0.9960–1.0051] |
| Elapsed | Median | 1.0003 [0.9969–1.0014] | 0.9978 [0.9966–0.9999] | 0.9997 [0.9957–1.0027] |

## What matched Astropy?

We checked **428,950,215 trial periods** per pass over 20,879
observations. The Rust code handled 66 band calls and delegated
0. There were 0 no-fit periods. We require the same
negative infinite power there and exclude the six unspecified fields
only in those positions. Every recorded comparison checked the eight
defined arrays by byte digest, layouts, warnings, input snapshots,
method restoration, winner order, masks and cuts.

Reconstructing all trial axes and refitting all 117 band maxima
with Astropy is a second check. It tests individual solutions. The
archived periodogram digests alone cannot prove that a different
input or machine will match. See the [rejection bound](../snr_screen/PROOF.md).

[Earlier Rust](https://github.com/BowangLan/rastropy/tree/bbc9e4f602ef00c17d73f287f457ffd6c625b9e0) · [Measured build](https://github.com/BowangLan/rastropy/tree/755b9ec0f39d075112bafef047ff6d246664f161) · [Verification code](verify.py)

CPython 3.12.16, Astropy 7.2.4, NumPy 2.5.5, Linux x86-64.

| Journal | Runner | Entries |
|---|---|---:|
| [known00.jsonl](known00.jsonl) | [Intel(R) Xeon(R) 6975P-C](https://github.com/BowangLan/rastropy/actions/runs/50730246362/job/156542252491) | 7 |
| [known01.jsonl](known01.jsonl) | [Intel(R) Xeon(R) 6975P-C](https://github.com/BowangLan/rastropy/actions/runs/50730246362/job/156542252620) | 7 |
| [known02.jsonl](known02.jsonl) | [Intel(R) Xeon(R) 6975P-C](https://github.com/BowangLan/rastropy/actions/runs/50730246362/job/156542252442) | 7 |
| [known03.jsonl](known03.jsonl) | [AMD EPYC 7763 64-Core Processor](https://github.com/BowangLan/rastropy/actions/runs/50730246362/job/156542252457) | 6 |
| [known04.jsonl](known04.jsonl) | [AMD EPYC 9V74 80-Core Processor](https://github.com/BowangLan/rastropy/actions/runs/50730246362/job/156542252309) | 6 |

Observation and label credits are in the [binary study](../keller_sample/README.md).
