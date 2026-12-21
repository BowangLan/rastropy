# Depth SNR with and without reported errors

[Both objectives](README.md) · [Plan](METHOD.md) · [Every solution](periods.csv) · [All process visits](visits.csv) · [Recorded fingerprints](journals.json)

## First-peak matches in the 15 in-range systems

Equal weights matched **6 of 15** periods. Accounting for
the reported errors matched **3 of 15**.

Of the 15 in-range Table 1 systems, **3 matched with both**,
3 with the first choice alone, 0 with the second alone and
9 with neither. Across all 33 binaries, 20 first-peak periods
changed, 0 switched bands, 16 masks changed and
4 post-search decisions changed.

The first choice assigns equal weights. The second uses inverse variances.
Each fit uses both bands and every original trial frequency.

- Gained none
- Lost J1637+4917, J1747+5529, J1513+7037

A direct match uses the first global maximum within one frequency
step, before any cuts. Other ties count additional systems with a
different equal maximum in range. Half and quarter refer to the
published period and can overlap the other-tie count.

| Label sample | Fit | Stars | Direct | Other tie | Half | Quarter | Miss |
|---|---|---:|---:|---:|---:|---:|---:|
| Table 1, in range | Equal weights | 15 | 6 | 4 | 0 | 0 | 9 |
| Table 1, in range | Reported errors | 15 | 3 | 3 | 0 | 0 | 12 |
| Table 1, all | Equal weights | 18 | 6 | 4 | 0 | 0 | 12 |
| Table 1, all | Reported errors | 18 | 3 | 3 | 0 | 0 | 15 |
| A3, Keller | Equal weights | 9 | 0 | 0 | 0 | 0 | 9 |
| A3, Keller | Reported errors | 9 | 0 | 0 | 0 | 0 | 9 |
| A3, Burdge | Equal weights | 3 | 2 | 0 | 1 | 0 | 0 |
| A3, Burdge | Reported errors | 3 | 0 | 0 | 1 | 0 | 2 |
| A4, Keller | Equal weights | 6 | 0 | 0 | 0 | 0 | 6 |
| A4, Keller | Reported errors | 6 | 0 | 0 | 0 | 0 | 6 |
| A4, Burdge | Equal weights | 6 | 0 | 0 | 1 | 0 | 5 |
| A4, Burdge | Reported errors | 6 | 0 | 0 | 1 | 0 | 5 |
| All, preferred | Equal weights | 33 | 6 | 4 | 1 | 0 | 26 |
| All, preferred | Reported errors | 33 | 3 | 3 | 1 | 0 | 29 |
| All, Keller | Equal weights | 33 | 6 | 4 | 0 | 0 | 27 |
| All, Keller | Reported errors | 33 | 3 | 3 | 0 | 0 | 30 |
| All with Burdge | Equal weights | 9 | 2 | 0 | 2 | 0 | 5 |
| All with Burdge | Reported errors | 9 | 0 | 0 | 2 | 0 | 7 |

Subgroups overlap. Miss excludes recognized half and quarter periods.
Preferred labels use Keller on Table 1 and A3, Burdge orbital periods on
A4. Alternative labels never change a fit or the primary denominator.

### What if we applied the search cuts?

The first two counts describe stars passing each cut independently.
The final columns count direct matches surviving the indicated cuts.
The fit ran on every system.

| Label sample | Fit | Initial screen | Post-search cuts | Direct and post | Direct and both |
|---|---|---:|---:|---:|---:|
| Table 1, in range | Equal weights | 13 | 15 | 6 | 4 |
| Table 1, in range | Reported errors | 13 | 13 | 3 | 2 |
| All, preferred | Equal weights | 29 | 31 | 6 | 4 |
| All, preferred | Reported errors | 29 | 27 | 3 | 2 |

## Every binary

Days are rounded for display. The calculations use unrounded frequencies.
A changed mask means a different set of observations in the winning
`transit_mask`, even if the total count looks the same. A minus sign
on a Table 1 row marks a period outside the nominal search range.

| System | Table | Reference | Equal weights | Outcome | Reported errors | Outcome | Mask changed |
|---|---|---:|---:|---|---:|---|---|
| J1637+4917 | 1 | 0.042707690 | 0.042707693 | Match | 0.042707753 | Miss | Yes |
| J0219+4623 | 1 | 0.058322480 | 0.058322564 | Other tie | 0.058322564 | Other tie | No |
| J2212+5347 | 1 | 0.058338980 | 0.058339034 | Miss | 0.058339034 | Miss | No |
| J1356+5705 | 1 | 0.063839600 | 0.031919861 | Miss | 0.031919861 | Miss | No |
| J1747+5529 | 1 | 0.063881270 | 0.063881262 | Match | 0.010098971 | Miss | Yes |
| J2048+1930 | 1 | 0.064860740 | 0.064861220 | Miss | 0.064860783 | Miss | Yes |
| J1758+7642 | 1 | 0.065666670 | 0.065666696 | Match | 0.065666696 | Match | No |
| J0609+3652 | 1 | 0.066044910 | 0.066045098 | Other tie | 0.066045064 | Miss | No |
| J1100+5210 | 1 | 0.066881960 | 0.066882160 | Other tie | 0.066882126 | Other tie | No |
| J1513+7037 | 1 | 0.068823750 | 0.068823772 | Match | 0.010189788 | Miss | Yes |
| J1844+4857 | 1 | 0.072669280 | 0.072669478 | Miss | 0.072669353 | Miss | Yes |
| J1644+2434 | 1 | 0.080105330 | 0.080105770 | Other tie | 0.080105770 | Other tie | No |
| J2036+5506 | 1 | 0.081559100 | 0.081559250 | Miss | 0.081559250 | Miss | No |
| J2219+5628 | 1 | 0.087955220 | 0.087955228 | Match | 0.087955166 | Match | No |
| J1724+6044 | 1 | 0.088729020 | 0.088729059 | Match | 0.088729059 | Match | No |
| J2131+4654 | 1 − | 0.129968110 | 0.064984467 | Miss | 0.064983995 | Miss | Yes |
| J1920+2722 | 1 − | 0.149368000 | 0.074684835 | Miss | 0.080927959 | Miss | Yes |
| J1936+3710 | 1 − | 0.238349940 | 0.092449663 | Miss | 0.094203429 | Miss | Yes |
| J0113+2257 | A3 | 0.093370000 | 0.093372955 | Miss | 0.093372879 | Miss | Yes |
| J0538+1953 | A3 | 0.010030000 | 0.010030131 | Miss | 0.010080805 | Miss | Yes |
| J0722-1839 | A3 | 0.016460000 | 0.008232344 | Miss | 0.008232344 | Miss | No |
| J0935+1619 | A3 | 0.064050000 | 0.064046383 | Miss | 0.064046638 | Miss | Yes |
| NZ_Boo | A3 | 0.058910000 | 0.058909469 | Miss | 0.058909496 | Miss | Yes |
| OV_Boo | A3 | 0.046260000 | 0.046258339 | Miss | 0.046258339 | Miss | No |
| Gaia14aae | A3 | 0.034520000 | 0.034519560 | Miss | 0.034519570 | Miss | Yes |
| J1901+5309 | A3 | 0.028200000 | 0.028195702 | Miss | 0.014097850 | Miss | Yes |
| WZ_Sge | A3 | 0.028340000 | 0.028343848 | Miss | 0.028343841 | Miss | No |
| J1539+5027 | A4 | 0.004800828 | 0.004800821 | Miss | 0.004800821 | Miss | No |
| J1749+0924 | A4 | 0.018356874 | 0.013717318 | Miss | 0.012596280 | Miss | Yes |
| J1905+3134 | A4 | 0.011946347 | 0.011946360 | Miss | 0.011946360 | Miss | No |
| J1946+3203 | A4 | 0.023308118 | 0.011654068 | Miss | 0.011654068 | Miss | No |
| J2029+1534 | A4 | 0.014491395 | 0.007245700 | Half | 0.007245700 | Half | No |
| J2055+4651 | A4 | 0.039130441 | 0.039130381 | Miss | 0.019565192 | Miss | Yes |

## Which measurements contributed to the score?

An independent scalar reconstruction checked the winning period, score, depth,
duration and center for every band before recording the fitted weights.
The phase bins used in scoring can select different observations from
the geometric eclipse mask. We compare **identities** even when the
counts agree. A small residual means the total weight outside the
winning bins is less than half the smallest single-epoch weight.
See [the binning diagnostic](BOXES.md) and [all individual boxes](boxes.csv).

| Weights | Winners | N | Bins differ from mask | More in bins | More in mask | Small residual |
|---|---|---:|---:|---:|---:|---:|
| Equal weights | Both bands | 66 | 2 | 2 | 0 | 0 |
| Equal weights | Overall | 33 | 0 | 0 | 0 | 0 |
| Reported errors | Both bands | 66 | 9 | 6 | 1 | 0 |
| Reported errors | Overall | 33 | 2 | 1 | 0 | 0 |

## Timings with the reported errors

The same `objective="snr"` and per-observation `dy` were used in every
timed call. Each method searched 428,950,215 periods. The unweighted
fits come from separate studies and enter only the scientific comparison.

Sum the clock for CSV input, preparation, both grids, the two public power
calls, the selected masks and candidates. Scope entry and exit count.
Exclude interpreter startup, imports, hashing, additional tied solutions
and matching against known periods. Resample whole systems within each
of the five hosts, with 10,000 matched draws and seed 3832026.

## What each pass cost

All times sum individual searches across five runners, one logical CPU per star.
Elapsed totals describe serial work. Peak RSS is the largest process measurement
in the pass and includes verification. CPU and elapsed times exclude verification.

| Implementation | Pass | CPU min | Elapsed min | Peak MiB |
|---|---|---:|---:|---:|
| Astropy | Primary | 376.500 | 376.539 | 1057.7 |
| Astropy | Repeat | 377.730 | 377.769 | 1057.1 |
| Earlier Rust | Primary | 39.736 | 39.741 | 1070.7 |
| Earlier Rust | Repeat | 39.693 | 39.699 | 1070.4 |
| Rastropy | Primary | 23.202 | 23.206 | 1070.6 |
| Rastropy | Repeat | 23.240 | 23.244 | 1070.8 |

### Where the primary CPU time went

Read includes photometry and initial cuts. Grid includes model construction.
Search includes the scope if enabled, the first maximum, mask and candidate.
The two band columns exclude grid construction. Units are seconds.

| Implementation | Read | Both grids | Short search | Long search |
|---|---:|---:|---:|---:|
| Astropy | 1.085 | 1.893 | 720.872 | 21866.141 |
| Earlier Rust | 1.045 | 1.837 | 165.778 | 2215.477 |
| Rastropy | 1.057 | 1.860 | 104.799 | 1284.429 |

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
| CPU | Total | Astropy | 16.227 [15.480–16.943] | Faster |
| CPU | Total | Earlier Rust | 1.713 [1.638–1.790] | Faster |
| CPU | Median | Astropy | 16.101 [15.011–16.800] | Faster |
| CPU | Median | Earlier Rust | 1.644 [1.608–1.696] | Faster |
| Elapsed | Total | Astropy | 16.226 [15.479–16.942] | Faster |
| Elapsed | Total | Earlier Rust | 1.713 [1.638–1.790] | Faster |
| Elapsed | Median | Astropy | 16.099 [15.010–16.799] | Faster |
| Elapsed | Median | Earlier Rust | 1.644 [1.608–1.696] | Faster |

### Primary divided by independent repeat

| Clock | Statistic | Astropy | Earlier Rust | Rastropy |
|---|---|---:|---:|---:|
| CPU | Total | 0.9967 [0.9930–1.0007] | 1.0011 [0.9920–1.0115] | 0.9984 [0.9949–1.0020] |
| CPU | Median | 0.9992 [0.9973–1.0013] | 0.9999 [0.9977–1.0019] | 0.9983 [0.9952–0.9991] |
| Elapsed | Total | 0.9967 [0.9930–1.0007] | 1.0011 [0.9919–1.0115] | 0.9984 [0.9949–1.0020] |
| Elapsed | Median | 0.9992 [0.9973–1.0013] | 0.9999 [0.9977–1.0018] | 0.9983 [0.9952–0.9991] |

## Equality with Astropy

All 198 workers finished. Each accelerated pass included
66 native calls and 0 delegations. Of the
428,950,215 trials, 0 had no valid fit.
On those trials negative infinite power must match and the other
six output slots are unspecified. The full call must delegate.
Every defined output, array layout, mask, and candidate was compared
in the original run. The checks include bindings, warnings, input
state and native library identity.

The [verifier](verify.py) also reconstructs the original period axes and refits
the 78 tied and unique band maxima, plus each no-fit point.
The [proof](PROOF.md) covers the numerical bound for discarding
windows. Measured equality applies to the tested inputs and builds.
Errors can depend on magnitude. Reweighting these observations can
change which periods rank highest. It does not establish a better
noise model or a detection rate for new systems.

Linux x86-64, CPython 3.12.16, Astropy 7.2.4, NumPy 2.5.5.

[Earlier Rust](https://github.com/BowangLan/rastropy/tree/5706ec9e4e8d7a92a0aa374beca22709f4fe7e44) · [Measured Rust](https://github.com/BowangLan/rastropy/tree/826c8878dc2a53ab13af576a33272e28b7d06530) · [Source and data credits](../keller_sample/README.md)

| Journal | Runner | Entries |
|---|---|---:|
| [snr00.jsonl](snr00.jsonl) | [Intel(R) Xeon(R) 6975P-C](https://github.com/BowangLan/rastropy/actions/runs/50746882260/job/156594619622) | 7 |
| [snr01.jsonl](snr01.jsonl) | [AMD EPYC 9V74 80-Core Processor](https://github.com/BowangLan/rastropy/actions/runs/50746882260/job/156594619614) | 7 |
| [snr02.jsonl](snr02.jsonl) | [INTEL(R) XEON(R) PLATINUM 8573C](https://github.com/BowangLan/rastropy/actions/runs/50746882260/job/156594619607) | 7 |
| [snr03.jsonl](snr03.jsonl) | [AMD EPYC 7763 64-Core Processor](https://github.com/BowangLan/rastropy/actions/runs/50746882260/job/156594619459) | 6 |
| [snr04.jsonl](snr04.jsonl) | [Intel(R) Xeon(R) 6975P-C](https://github.com/BowangLan/rastropy/actions/runs/50746882260/job/156594619498) | 6 |
