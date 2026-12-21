# Searching more frequencies for 33 known eclipsing binaries

[Study plan](METHOD.md) · [Predictions for each star](predictions.csv) · [All visits](visits.csv) · [Reading the charts](README.md)

## Which published periods did the search recover?

Keep the tolerance at one **original** frequency step. Select the first maximum using band order and interleaved frequency index. A matching later tie counts only in the separate tie column. The own-step test uses one step of the grid being tested.

| Density | Trial periods across all 33 | First matches / 15 | More via ties | Own step / 15 | Changed eclipse mask / 15 |
|---|---:|---:|---:|---:|---:|
| 1× | 428,950,215 | **5** | 4 | 5 | 0 |
| 2× | 857,900,392 | **5** | 5 | 2 | 1 |
| 4× | 1,715,800,744 | **3** | 6 | 0 | 4 |

The primary group contains the 15 in-range systems in Keller Table 1. The comparison below names every change relative to the original grid.

| Criterion | Grid | Gained | Lost |
|---|---:|---|---|
| First peak | 2× | J1844+4857 | J1724+6044 |
| First peak | 4× | J1844+4857 | J1637+4917 · J1758+7642 · J1724+6044 |
| Allowing equal maxima | 2× | J1844+4857 | — |
| Allowing equal maxima | 4× | J1844+4857 | J1637+4917 |
| Own step | 2× | — | J1758+7642 · J2219+5628 · J1724+6044 |
| Own step | 4× | — | J1637+4917 · J1747+5529 · J1758+7642 · J2219+5628 · J1724+6044 |

## What happened across all 33 binaries?

The [previous label choices](../keller_sample/REPORT.md) apply throughout. Table A4 uses Burdge periods in seconds and the other targets use Keller periods as printed. This broader count includes systems outside the trial range. Passing a cut does not alter a period match.

| Density | First / 33 | More via ties | Own step | Post cuts | Both cuts | Period changed | Mask changed | Mask changed at equal power |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1× | 5 | 4 | 5 | 25 | 24 | 0 | 0 | 0 |
| 2× | 6 | 5 | 3 | 25 | 24 | 17 | 6 | 0 |
| 4× | 4 | 6 | 0 | 25 | 24 | 25 | 13 | 0 |

## Does the fitted eclipse predict later dimming?

The period, center and width of the first peak define the window for **36,017 later observations**. The [phase test](README.md#test-a-prediction-in-later-observations) requires a one-sided phase fraction no greater than 1/1,980. All 99 predictions count. The later observations never affect which period or tied solution wins.

| Grid | Supported / 33 | Also pass post cuts | Also pass both cuts | Also match a label | Post cuts and label |
|---|---:|---:|---:|---:|---:|
| 1× | 0 | 0 | 0 | 0 | 0 |
| 2× | 0 | 0 | 0 | 0 | 0 |
| 4× | 0 | 0 | 0 | 0 | 0 |

Each unsupported prediction is assigned one reason, in the order shown.

| Grid | Insufficient observations | Width invalid | Fewer than 5 inside or outside | No positive rank sum | Too much phase at least as strong |
|---|---:|---:|---:|---:|---:|
| 1× | 0 | 0 | 0 | 6 | 27 |
| 2× | 0 | 0 | 0 | 6 | 27 |
| 4× | 0 | 0 | 0 | 5 | 28 |

The phase test assumes a uniform relative phase. Cadence, timing drift, photometry, missing faint detections and selection can all change the result. Failure to pass does not exclude a real eclipse. These 33 labeled targets cannot measure a survey false-alarm rate or establish completeness.

## Could the phase test have passed?

This additional diagnostic keeps the original pass rule. Fix the observation times and eclipse window. Give every in-window point the same faint magnitude and every other point the same brighter magnitude. The resulting rotation fraction is the [lowest possible for that window](../PHASE.md). We checked it independently by intersecting the allowed arcs for every observation.

| Forecast | Too few points or invalid window | Timing alone rules out a pass | Pass possible | Actual passes |
|---|---:|---:|---:|---:|
| 1× | 0 | 23 | 10 | 0 |
| 2× | 0 | 22 | 11 | 0 |
| 4× | 0 | 22 | 11 | 0 |

Pass possible means some assignment of magnitudes could pass on these dates. It gives no probability for a physical eclipse. This check does not change the observed tests or the denominator.


## Results by star

Each cell gives the distance of the first peak from its reference in original frequency steps. **Bold** denotes a direct match. A dagger marks a miss with a matching equally high peak. An asterisk marks a change in which discovery observations are inside the fitted window. The last column lists grids with support on later data. The CSV retains full precision and the exact phase lengths.

| Table | Target | Epochs, early / later | Original | Twice | Fourfold | Later support |
|---|---|---:|---:|---:|---:|---|
| 1 | J1637+4917 | 897 / 2563 | **0.1907** | **0.1907** | 1.9407\* | — |
| 1 | J0219+4623 | 259 / 745 | 2.7716† | 2.7716† | 2.7716† | — |
| 1 | J2212+5347 | 866 / 634 | 1.9933 | 2.4933 | 2.4933 | — |
| 1 | J1356+5705 | 1049 / 2819 | 2,030,671.3 | 2,030,671.3 | 2,030,671.3 | — |
| 1 | J1747+5529 | 1043 / 1024 | **0.2329** | **0.2329** | **0.5171**\* | — |
| 1 | J2048+1930 | 301 / 845 | 14.3 | 14.3 | 14.3 | — |
| 1 | J1758+7642 | 658 / 1155 | **0.7615** | **0.7615** | 1.0115† | — |
| 1 | J0609+3652 | 356 / 1339 | 5.5295† | 6.0295† | 6.2795† | — |
| 1 | J1100+5210 | 295 / 1051 | 5.7738† | 6.2738† | 6.5238† | — |
| 1 | J1513+7037 | 434 / 1320 | 10,420,155.4 | 10,420,155.4 | 10,420,155.4 | — |
| 1 | J1844+4857 | 1189 / 827 | 4.7401 | **0.7599**\* | **0.7599**\* | — |
| 1 | J1644+2434 | 664 / 1619 | 7.9945† | 8.4945† | 8.4945† | — |
| 1 | J2036+5506 | 505 / 688 | 2.8455 | 2.8455 | 2.0955\* | — |
| 1 | J2219+5628 | 802 / 613 | **0.1223** | **0.6223** | **0.6223** | — |
| 1 | J1724+6044 | 868 / 1711 | **0.6055** | 1.1055† | 1.3555† | — |
| 1 | J2131+4654 | 1042 / 1201 | 964,276.5 | 964,260.0\* | 964,260.0\* | — |
| 1 | J1920+2722 | 673 / 949 | 814,899.7 | 814,899.2 | 814,898.9\* | — |
| 1 | J1936+3710 | 479 / 747 | 804,614.3 | 804,614.3 | 804,614.3 | — |
| A3 | J0113+2257 | 342 / 986 | 42.0 | 42.0 | 42.3 | — |
| A3 | J0538+1953 | 215 / 51 | 64,525.9 | 7,729.4\* | 7,729.4\* | — |
| A3 | J0722-1839 | 306 / 278 | 766,557.0 | 766,556.5 | 766,556.5 | — |
| A3 | J0935+1619 | 123 / 724 | 93.6 | 93.6 | 93.4 | — |
| A3 | NZ Boo | 559 / 1214 | 19.5 | 19.5 | 19.5 | — |
| A3 | OV Boo | 730 / 1687 | 98.3 | 98.3 | 98.3 | — |
| A3 | Gaia14aae | 909 / 1810 | 46.5 | 46.5 | 45.8\* | — |
| A3 | J1901+5309 | 1674 / 1884 | 692.6 | 692.1\* | 691.8\* | — |
| A3 | WZ Sge | 471 / 810 | 580.3 | 580.8 | 575.5\* | — |
| A4 | J1539+5027 | 512 / 696 | 2.9388 | **0.4388**\* | **0.4388**\* | — |
| A4 | J1749+0924 | 292 / 898 | 4,705,658.6 | 4,705,658.6 | 4,705,658.6 | — |
| A4 | J1905+3134 | 749 / 714 | 123,171.1 | 123,171.1 | 123,171.3 | — |
| A4 | J1946+3203 | 653 / 961 | 5,265,158.0 | 5,265,171.5\* | 5,265,171.5\* | — |
| A4 | J2029+1534 | 174 / 494 | 3,288,937.2 | 3,288,936.7 | 3,288,930.5\* | — |
| A4 | J2055+4651 | 790 / 960 | 3,233,447.9 | 3,233,446.4 | 3,233,446.4 | — |

## Did four times the frequency density fit the original budget?

Astropy measured the original grid. Rastropy measured all four interleaved subsets. The middle density uses two of those subsets and has no independent timing. Subtract each fine run from the corresponding original run. Positive minutes mean time left. For equal amounts of work see the [separate three-way comparison](../bls_screen/REPORT.md).

| Clock | Astropy 1×, min | Rastropy 4×, min | Minutes left [95%] | Repeat left | Decision |
|---|---:|---:|---:|---:|---|
| CPU | 209.53 | 73.99 | 135.54 [118.24, 153.78] | 134.97 | Fits |
| Elapsed | 209.56 | 74.01 | 135.56 [118.25, 153.80] | 134.98 | Fits |

The 95% intervals resample 11 whole runner partitions in matched sets of three stars, 10,000 times. Both primary-to-repeat intervals must lie in [0.95, 1.05] on each clock. A failed check withholds the verdict for that clock. A positive lower endpoint and enough time on the repeat are required to claim the search fits. Other limits are in the [timing protocol](METHOD.md).

| Implementation and grid | Repeat CPU min | CPU ratio [95%] | Repeat elapsed min | Elapsed ratio [95%] | Peak MiB, either run |
|---|---:|---:|---:|---:|---:|
| Astropy 1× | 208.64 | 1.004 [1.000, 1.008] | 208.67 | 1.004 [1.000, 1.008] | 1073.4 |
| Rastropy 4× | 73.67 | 1.004 [1.002, 1.007] | 73.69 | 1.004 [1.002, 1.007] | 1072.9 |

The clocks sum CSV input, initial cuts, grid and model preparation, the search with scope and mask, and candidate selection. Process startup, imports, hashing, additional verification, archive downloads and validation on later data are outside these clocks. Peak process memory includes checks. Elapsed time sums visits even when partitions run concurrently. The additional Astropy validation visit for each star is excluded from both budgets.

## Reproduction records

Each of the 264 subsets has an Astropy comparison. Per complete fine search, Rastropy handled 264 calls and delegated 0 to Astropy. The records include 499 subset maxima and 0 trials without a valid fit. The checks include input and model state, array layout and content, every equal maximum and its mask, the first candidate, call routing and restoration of the original bindings. The [no-fit rule](../eclipse_selection/completion/README.md) compares all defined fields.

[Measurement source](https://github.com/BowangLan/rastropy/tree/fc051676874638669e4c0e48df51dcc29111845a) · [Public wheel](https://github.com/BowangLan/rastropy/releases/tag/preview-20261221-b6811fd) · [All jobs](https://github.com/BowangLan/rastropy/actions/runs/50707649220)

| Partition | Runner CPU | Per-target records |
|---|---|---|
| [0](https://github.com/BowangLan/rastropy/actions/runs/50707649220/job/156470749380) | Intel(R) Xeon(R) 6975P-C | [J1637+4917](density00.json), [J1644+2434](density11.json), [NZ_Boo](density22.json) |
| [1](https://github.com/BowangLan/rastropy/actions/runs/50707649220/job/156470749489) | AMD EPYC 9V45 96-Core Processor | [J0219+4623](density01.json), [J2036+5506](density12.json), [OV_Boo](density23.json) |
| [2](https://github.com/BowangLan/rastropy/actions/runs/50707649220/job/156470749343) | AMD EPYC 9V74 80-Core Processor | [J2212+5347](density02.json), [J2219+5628](density13.json), [Gaia14aae](density24.json) |
| [3](https://github.com/BowangLan/rastropy/actions/runs/50707649220/job/156470749316) | Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz | [J1356+5705](density03.json), [J1724+6044](density14.json), [J1901+5309](density25.json) |
| [4](https://github.com/BowangLan/rastropy/actions/runs/50707649220/job/156470749257) | AMD EPYC 9V74 80-Core Processor | [J1747+5529](density04.json), [J2131+4654](density15.json), [WZ_Sge](density26.json) |
| [5](https://github.com/BowangLan/rastropy/actions/runs/50707649220/job/156470749365) | AMD EPYC 7763 64-Core Processor | [J2048+1930](density05.json), [J1920+2722](density16.json), [J1539+5027](density27.json) |
| [6](https://github.com/BowangLan/rastropy/actions/runs/50707649220/job/156470749016) | AMD EPYC 7763 64-Core Processor | [J1758+7642](density06.json), [J1936+3710](density17.json), [J1749+0924](density28.json) |
| [7](https://github.com/BowangLan/rastropy/actions/runs/50707649220/job/156470749333) | AMD EPYC 9V45 96-Core Processor | [J0609+3652](density07.json), [J0113+2257](density18.json), [J1905+3134](density29.json) |
| [8](https://github.com/BowangLan/rastropy/actions/runs/50707649220/job/156470749433) | AMD EPYC 9V45 96-Core Processor | [J1100+5210](density08.json), [J0538+1953](density19.json), [J1946+3203](density30.json) |
| [9](https://github.com/BowangLan/rastropy/actions/runs/50707649220/job/156470749550) | AMD EPYC 7763 64-Core Processor | [J1513+7037](density09.json), [J0722-1839](density20.json), [J2029+1534](density31.json) |
| [10](https://github.com/BowangLan/rastropy/actions/runs/50707649220/job/156470749293) | AMD EPYC 9V45 96-Core Processor | [J1844+4857](density10.json), [J0935+1619](density21.json), [J2055+4651](density32.json) |
