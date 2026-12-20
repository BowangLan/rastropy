# Which periods came back?

[Findings](README.md) · [Prespecified method](METHOD.md) · [Exploratory diagnostics](INTERPRETATION.md) · [Verifier](verify.py)

One global maximum per target. The first maximum wins ties. Direct matches need a frequency within one step of the published frequency. The 2f and 4f columns apply the same tolerance to those multiples of the frequency. They are separate from direct matches. Misses satisfy none of those three checks. The last column counts first-peak failures with an equal maximum inside the direct tolerance.

| Sample | Targets | In range | Direct | 2f | 4f | Misses | Other tie matches |
|---|---:|---:|---:|---:|---:|---:|---:|
| Table 1 | 18 | 15 | 5 | 0 | 0 | 13 | 4 |
| Table 1 in range | 15 | 15 | 5 | 0 | 0 | 10 | 4 |
| A3 | 9 | 9 | 0 | 0 | 0 | 9 | 0 |
| A4, Burdge periods | 6 | 6 | 0 | 0 | 0 | 6 | 0 |
| A4, Keller periods | 6 | 6 | 0 | 0 | 0 | 6 | 0 |
| A3, Burdge subset | 3 | 3 | 1 | 1 | 0 | 1 | 0 |
| All Burdge references | 9 | 9 | 1 | 1 | 0 | 7 | 0 |
| All Keller references | 33 | 30 | 5 | 0 | 0 | 28 | 4 |
| Combined for budgets | 33 | 30 | 5 | 0 | 0 | 28 | 4 |

The rows overlap. Do not sum them. Table 1 and A3 use Keller periods. A4 uses Burdge orbital periods for its main test. The combined budget view uses these same three choices. All 33 positions were supplied, including the six A4 systems absent from the original input catalog.

## Selection

We searched every target even if it failed a cut. Before and After count the stars passing each group of cuts in isolation. Both counts their intersection. The last three columns restrict the counts to direct matches.

| Sample | Before | After | Both | Matched with both | Matched after only | Additional matches |
|---|---:|---:|---:|---:|---:|---:|
| Table 1 | 16 | 17 | 16 | 4 | 5 | 1 |
| A3 | 9 | 8 | 8 | 0 | 0 | 0 |
| A4, Burdge periods | 4 | 0 | 0 | 0 | 0 | 0 |
| Combined for budgets | 29 | 25 | 24 | 4 | 5 | 1 |

## Same two grids, one logical CPU per search

Times are totals in seconds, accumulated across 33 targets on five runners. CPU measures processing time. Wall measures elapsed time summed over individual searches. Neither is the total duration of the parallel experiment. Peak memory includes verification in each worker.

| Clock | Astropy | Astropy repeat | Rastropy | Rastropy repeat | Saved |
|---|---:|---:|---:|---:|---:|
| WALL | 14,393.35 | 14,354.35 | 1,881.72 | 1,871.72 | 12,511.63 |
| CPU | 14,391.19 | 14,352.17 | 1,881.41 | 1,871.42 | 12,509.77 |
| Max RSS, MiB | 893.3 | 892.6 | 985.0 | 985.2 | — |

The ratio of sums describes this batch. The median describes a typical paired ratio among these 33 systems. Controls divide each implementation's first time by its own repeat. Intervals resample 10,000 sets of complete targets within runner. Only qualified rows support a speed claim. Raw ratios remain visible when the repeat interval extends outside 0.95–1.05.

| Clock | Statistic | Astropy / Rastropy | Astropy control | Rastropy control | Decision |
|---|---|---:|---:|---:|---|
| WALL | Ratio of sums | 7.649 [7.512, 7.781] | 1.003 [0.996, 1.009] | 1.005 [1.001, 1.010] | Faster |
| WALL | Median of ratios | 7.765 [7.637, 7.931] | 0.999 [0.995, 1.002] | 1.003 [1.000, 1.008] | Faster |
| CPU | Ratio of sums | 7.649 [7.512, 7.781] | 1.003 [0.996, 1.009] | 1.005 [1.001, 1.010] | Faster |
| CPU | Median of ratios | 7.765 [7.637, 7.931] | 0.999 [0.995, 1.002] | 1.003 [1.000, 1.008] | Faster |

## How far can one CPU get?

Keep the same seeded order and stop before the next complete target exceeds the budget. No star is skipped. Matched uses the combined references with no cuts. The last column gives the same direct match test using only the printed Keller values, including A4. The survey population and the cost of selecting, downloading and vetting these candidates are outside this replay.

| Core-hours | Run | Used, h | Searched | Matched | Matched with both cuts | Matched after only | Printed only |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | Astropy | 0.977 | 8 | 2 | 2 | 2 | 2 |
| 1 | Astropy repeat | 0.970 | 8 | 2 | 2 | 2 | 2 |
| 1 | Rastropy | 0.523 | 33 | 5 | 4 | 5 | 5 |
| 1 | Rastropy repeat | 0.520 | 33 | 5 | 4 | 5 | 5 |
| 2 | Astropy | 1.986 | 16 | 2 | 2 | 2 | 2 |
| 2 | Astropy repeat | 1.983 | 16 | 2 | 2 | 2 | 2 |
| 2 | Rastropy | 0.523 | 33 | 5 | 4 | 5 | 5 |
| 2 | Rastropy repeat | 0.520 | 33 | 5 | 4 | 5 | 5 |
| 4 | Astropy | 3.998 | 33 | 5 | 4 | 5 | 5 |
| 4 | Astropy repeat | 3.987 | 33 | 5 | 4 | 5 | 5 |
| 4 | Rastropy | 0.523 | 33 | 5 | 4 | 5 | 5 |
| 4 | Rastropy repeat | 0.520 | 33 | 5 | 4 | 5 | 5 |

Target order was J2036+5506, NZ Boo, J0538+1953, J2131+4654, J2055+4651, J1758+7642, J1920+2722, J2219+5628, J0722-1839, J1946+3203, J1844+4857, WZ Sge, J1356+5705, J2048+1930, J1749+0924, J2212+5347, J1539+5027, J2029+1534, J0113+2257, J1513+7037, J1637+4917, J1644+2434, J0935+1619, J1724+6044, J1100+5210, J0609+3652, J1905+3134, J1901+5309, J1936+3710, J0219+4623, Gaia14aae, J1747+5529, OV Boo.

## Every first peak

Periods are in days. Steps is the absolute offset in units of the winning band's frequency step. The nearest equal maximum can be the first one. Matching masks count the tied periods with the same in-eclipse measurements as the first peak, including that peak. Each target links to its record.

| Target | Table | Reference | First peak | Steps | Nearest tie, steps | Matching masks / maxima | Match, f | Cuts failed |
|---|---|---:|---:|---:|---:|---:|---:|---|
| [J1637+4917](target00.json) | 1 | 0.0427076900 | 0.0427076929 | 0.191 | 0.191 | 1/1 | 1 | — |
| [J0219+4623](target01.json) | 1 | 0.0583224800 | 0.0583225638 | 2.772 | 0.772 | 3/3 | — | — |
| [J2212+5347](target02.json) | 1 | 0.0583389800 | 0.0583390340 | 1.993 | 1.993 | 1/1 | — | — |
| [J1356+5705](target03.json) | 1 | 0.0638396000 | 0.0319198608 | 2,030,671.327 | 2,030,671.327 | 1/1 | — | — |
| [J1747+5529](target04.json) | 1 | 0.0638812700 | 0.0638812623 | 0.233 | 0.233 | 2/2 | 1 | — |
| [J2048+1930](target05.json) | 1 | 0.0648607400 | 0.0648612203 | 14.283 | 14.283 | 1/1 | — | — |
| [J1758+7642](target06.json) | 1 | 0.0656666700 | 0.0656666964 | 0.761 | 0.761 | 1/1 | 1 | — |
| [J0609+3652](target07.json) | 1 | 0.0660449100 | 0.0660450978 | 5.530 | 0.530 | 6/6 | — | — |
| [J1100+5210](target08.json) | 1 | 0.0668819600 | 0.0668821605 | 5.774 | 0.226 | 7/7 | — | — |
| [J1513+7037](target09.json) | 1 | 0.0688237500 | 0.0103985117 | 10,420,155.415 | 10,420,155.415 | 1/1 | — | nonpositive skew, duration exceeds half the period |
| [J1844+4857](target10.json) | 1 | 0.0726692800 | 0.0726694781 | 4.740 | 1.740 | 4/4 | — | — |
| [J1644+2434](target11.json) | 1 | 0.0801053300 | 0.0801057702 | 7.995 | 0.005 | 9/9 | — | — |
| [J2036+5506](target12.json) | 1 | 0.0815591000 | 0.0815592496 | 2.846 | 2.846 | 1/1 | — | — |
| [J2219+5628](target13.json) | 1 | 0.0879552200 | 0.0879552275 | 0.122 | 0.122 | 2/2 | 1 | — |
| [J1724+6044](target14.json) | 1 | 0.0887290200 | 0.0887290593 | 0.605 | 0.605 | 1/1 | 1 | low variance |
| [J2131+4654](target15.json) | 1 | 0.1299681100 | 0.0649837258 | 964,276.521 | 964,276.521 | 1/1 | — | — |
| [J1920+2722](target16.json) | 1 | 0.1493680000 | 0.0746848354 | 814,899.669 | 814,899.669 | 1/1 | — | — |
| [J1936+3710](target17.json) | 1 | 0.2383499400 | 0.0924496630 | 804,614.295 | 804,614.295 | 1/1 | — | — |
| [J0113+2257](target18.json) | A3 | 0.0933700000 | 0.0933731817 | 42.019 | 42.019 | 1/1 | — | — |
| [J0538+1953](target19.json) | A3 | 0.0100300000 | 0.0100808046 | 64,525.935 | 64,525.935 | 1/1 | — | duration exceeds half the period |
| [J0722-1839](target20.json) | A3 | 0.0164600000 | 0.0082323443 | 766,557.050 | 766,557.050 | 2/2 | — | — |
| [J0935+1619](target21.json) | A3 | 0.0640500000 | 0.0640470196 | 93.611 | 93.611 | 18/18 | — | — |
| [NZ Boo](target22.json) | A3 | 0.0589100000 | 0.0589094687 | 19.509 | 19.509 | 1/1 | — | — |
| [OV Boo](target23.json) | A3 | 0.0462600000 | 0.0462583388 | 98.311 | 98.311 | 1/1 | — | — |
| [Gaia14aae](target24.json) | A3 | 0.0345200000 | 0.0345195601 | 46.527 | 46.527 | 1/1 | — | — |
| [J1901+5309](target25.json) | A3 | 0.0282000000 | 0.0281956957 | 692.571 | 692.571 | 1/1 | — | — |
| [WZ Sge](target26.json) | A3 | 0.0283400000 | 0.0283438480 | 580.257 | 579.257 | 2/2 | — | — |
| [J1539+5027](target27.json) | A4 | 0.0048008280 | 0.0048008227 | 2.939 | 2.939 | 1/1 | — | duration exceeds half the period |
| [J1749+0924](target28.json) | A4 | 0.0183568737 | 0.0105723768 | 4,705,658.649 | 4,705,658.649 | 1/1 | — | low variance, duration exceeds half the period |
| [J1905+3134](target29.json) | A4 | 0.0119463473 | 0.0120910762 | 123,171.064 | 123,170.064 | 2/2 | — | nonpositive skew, duration exceeds half the period |
| [J1946+3203](target30.json) | A4 | 0.0233081182 | 0.0116540565 | 5,265,158.038 | 5,265,158.038 | 1/1 | — | duration exceeds half the period |
| [J2029+1534](target31.json) | A4 | 0.0144913947 | 0.0100809353 | 3,288,937.241 | 3,288,937.241 | 1/1 | — | duration exceeds half the period |
| [J2055+4651](target32.json) | A4 | 0.0391304410 | 0.0195651887 | 3,233,447.917 | 3,233,447.917 | 1/1 | — | excluded period |

## What can rounding explain?

These are [exploratory diagnostics](INTERPRETATION.md). The nearest of the three frequency multiples is chosen separately for each published period only to describe the offset. The best possible offset allows half a unit in the last printed digit. Drift is measured in fitted eclipse durations at that multiple using the original label. A large drift or a small residual cannot establish the physical interpretation of an event.

| Target | Label | Printed period | Nearest f | Offset, steps | Best possible, steps | Within one after rounding? | Drift, widths |
|---|---|---:|---:|---:|---:|---|---:|
| [J1637+4917](target00.json) | Keller | 0.04270769 d | 1 | 0.191 | 0.000 | yes | 0.081 |
| [J0219+4623](target01.json) | Keller | 0.05832248 d | 1 | 2.772 | 2.606 | no | 0.205 |
| [J2212+5347](target02.json) | Keller | 0.05833898 d | 1 | 1.993 | 1.809 | no | 0.185 |
| [J1356+5705](target03.json) | Keller | 0.06383960 d | 2 | 7.738 | 7.420 | no | 2.470 |
| [J1747+5529](target04.json) | Keller | 0.06388127 d | 1 | 0.233 | 0.083 | yes | 0.019 |
| [J2048+1930](target05.json) | Keller | 0.06486074 d | 1 | 14.283 | 14.135 | no | 0.586 |
| [J1758+7642](target06.json) | Keller | 0.06566667 d | 1 | 0.761 | 0.618 | yes | 0.313 |
| [J0609+3652](target07.json) | Keller | 0.06604491 d | 1 | 5.530 | 5.382 | no | 1.141 |
| [J1100+5210](target08.json) | Keller | 0.06688196 d | 1 | 5.774 | 5.630 | no | 0.613 |
| [J1513+7037](target09.json) | Keller | 0.06882375 d | 4 | 4,856,424.198 | 4,856,423.659 | no | 31,961.762 |
| [J1844+4857](target10.json) | Keller | 0.07266928 d | 1 | 4.740 | 4.620 | no | 0.436 |
| [J1644+2434](target11.json) | Keller | 0.08010533 d | 1 | 7.995 | 7.904 | no | 1.017 |
| [J2036+5506](target12.json) | Keller | 0.08155910 d | 1 | 2.846 | 2.750 | no | 0.147 |
| [J2219+5628](target13.json) | Keller | 0.08795522 d | 1 | 0.122 | 0.041 | yes | 0.034 |
| [J1724+6044](target14.json) | Keller | 0.08872902 d | 1 | 0.605 | 0.528 | yes | 0.043 |
| [J2131+4654](target15.json) | Keller | 0.12996811 d | 2 | 9.768 | 9.694 | no | 0.504 |
| [J1920+2722](target16.json) | Keller | 0.14936800 d | 2 | 18.231 | 18.177 | no | 0.862 |
| [J1936+3710](target17.json) | Keller | 0.23834994 d | 2 | 294,770.709 | 294,770.688 | no | 27,251.453 |
| [J0113+2257](target18.json) | Keller | 0.09337 d | 1 | 42.019 | 0.000 | yes | 2.483 |
| [J0538+1953](target19.json) | Keller | 0.010030 d | 1 | 64,525.935 | 63,887.710 | no | 411.692 |
| [J0538+1953](target19.json) | Burdge | 866.60331 s | 1 | 64,358.838 | 64,358.764 | no | 410.626 |
| [J0722-1839](target20.json) | Keller | 0.01646 d | 2 | 436.835 | 0.000 | yes | 359.618 |
| [J0722-1839](target20.json) | Burdge | 1422.548655 s | 2 | 0.481 | 0.480 | yes | 0.396 |
| [J0935+1619](target21.json) | Keller | 0.06405 d | 1 | 93.611 | 0.000 | yes | 3.795 |
| [NZ Boo](target22.json) | Keller | 0.05891 d | 1 | 19.509 | 0.000 | yes | 1.824 |
| [OV Boo](target23.json) | Keller | 0.04626 d | 1 | 98.311 | 0.000 | yes | 11.369 |
| [Gaia14aae](target24.json) | Keller | 0.03452 d | 1 | 46.527 | 0.000 | yes | 6.424 |
| [J1901+5309](target25.json) | Keller | 0.02820 d | 1 | 692.571 | 0.000 | yes | 122.047 |
| [J1901+5309](target25.json) | Burdge | 2436.10817 s | 1 | 0.114 | 0.104 | yes | 0.020 |
| [WZ Sge](target26.json) | Keller | 0.02834 d | 1 | 580.257 | 0.000 | yes | 10.409 |
| [J1539+5027](target27.json) | Keller | 0.004801 d | 1 | 98.319 | 0.000 | yes | 9.440 |
| [J1539+5027](target27.json) | Burdge | 414.7915404 s | 1 | 2.939 | 2.938 | no | 0.282 |
| [J1749+0924](target28.json) | Keller | 0.018357 d | 2 | 1,685,160.525 | 1,684,812.391 | no | 11,276.046 |
| [J1749+0924](target28.json) | Burdge | 1586.03389 s | 2 | 1,685,248.447 | 1,685,248.407 | no | 11,276.634 |
| [J1905+3134](target29.json) | Keller | 0.011946 d | 1 | 123,470.255 | 123,039.569 | no | 944.866 |
| [J1905+3134](target29.json) | Burdge | 1032.16441 s | 1 | 123,171.064 | 123,171.014 | no | 942.576 |
| [J1946+3203](target30.json) | Keller | 0.023308 d | 2 | 51.016 | 0.000 | yes | 0.376 |
| [J1946+3203](target30.json) | Burdge | 2013.82141 s | 2 | 2.372 | 2.346 | no | 0.017 |
| [J2029+1534](target31.json) | Keller | 0.014491 d | 1 | 3,288,732.501 | 3,288,473.100 | no | 20,983.227 |
| [J2029+1534](target31.json) | Burdge | 1252.056499 s | 1 | 3,288,937.241 | 3,288,937.238 | no | 20,984.534 |
| [J2055+4651](target32.json) | Keller | 0.039130 d | 2 | 62.356 | 0.000 | yes | 0.772 |
| [J2055+4651](target32.json) | Burdge | 3380.8701 s | 2 | 10.522 | 10.427 | no | 0.130 |

## Timing records

Within each pair the first number is the primary run and the second is an independent repeat. Times are seconds. MiB is the largest resident set among that implementation's two processes. Trial counts sum both grids.

| Target | Epochs | Periods | Astropy CPU | Rastropy CPU | Astropy wall | Rastropy wall | Peak MiB, Astropy / Rastropy |
|---|---:|---:|---:|---:|---:|---:|---:|
| [J1637+4917](target00.json) | 897 | 12,740,073 | 512.60 / 515.20 | 67.12 / 66.96 | 512.67 / 515.28 | 67.13 / 66.96 | 840.9 / 926.9 |
| [J0219+4623](target01.json) | 259 | 11,816,607 | 228.00 / 227.60 | 27.48 / 27.63 | 228.02 / 227.62 | 27.48 / 27.63 | 785.9 / 865.8 |
| [J2212+5347](target02.json) | 866 | 13,201,242 | 470.78 / 477.97 | 66.18 / 65.80 | 470.85 / 478.04 | 66.19 / 65.81 | 868.5 / 957.5 |
| [J1356+5705](target03.json) | 1049 | 13,611,964 | 489.45 / 490.72 | 60.90 / 59.30 | 489.53 / 490.80 | 60.91 / 59.31 | 893.3 / 985.2 |
| [J1747+5529](target04.json) | 1043 | 12,887,475 | 541.29 / 530.50 | 69.71 / 70.92 | 541.40 / 530.59 | 69.73 / 70.93 | 849.9 / 936.8 |
| [J2048+1930](target05.json) | 301 | 13,137,703 | 470.23 / 479.73 | 59.29 / 59.23 | 470.29 / 479.79 | 59.30 / 59.24 | 864.4 / 953.2 |
| [J1758+7642](target06.json) | 658 | 13,034,962 | 305.27 / 294.74 | 35.97 / 37.45 | 305.31 / 294.77 | 35.97 / 37.46 | 858.4 / 946.7 |
| [J0609+3652](target07.json) | 356 | 13,483,143 | 476.84 / 462.29 | 60.28 / 60.05 | 476.91 / 462.35 | 60.29 / 60.06 | 884.7 / 976.2 |
| [J1100+5210](target08.json) | 295 | 13,528,897 | 370.09 / 364.76 | 48.00 / 47.55 | 370.15 / 364.82 | 48.01 / 47.55 | 888.4 / 979.6 |
| [J1513+7037](target09.json) | 434 | 13,402,091 | 488.40 / 494.18 | 70.25 / 69.72 | 488.48 / 494.26 | 70.27 / 69.74 | 880.6 / 970.8 |
| [J1844+4857](target10.json) | 1189 | 13,265,126 | 543.12 / 533.98 | 73.71 / 72.58 | 543.20 / 534.06 | 73.72 / 72.59 | 872.2 / 961.9 |
| [J1644+2434](target11.json) | 664 | 12,236,975 | 247.95 / 254.08 | 31.47 / 30.36 | 247.98 / 254.11 | 31.48 / 30.37 | 811.0 / 893.9 |
| [J2036+5506](target12.json) | 505 | 13,285,211 | 489.14 / 492.16 | 64.39 / 64.32 | 489.21 / 492.23 | 64.40 / 64.33 | 873.3 / 963.0 |
| [J2219+5628](target13.json) | 802 | 13,201,246 | 492.77 / 467.23 | 61.84 / 58.65 | 492.85 / 467.30 | 61.85 / 58.66 | 868.5 / 958.0 |
| [J1724+6044](target14.json) | 868 | 12,740,458 | 526.46 / 513.23 | 66.27 / 66.49 | 526.56 / 513.32 | 66.29 / 66.50 | 840.6 / 926.7 |
| [J2131+4654](target15.json) | 1042 | 13,159,013 | 489.94 / 491.91 | 76.14 / 76.18 | 490.01 / 491.98 | 76.16 / 76.19 | 865.8 / 954.7 |
| [J1920+2722](target16.json) | 673 | 12,780,880 | 265.77 / 269.05 | 33.70 / 33.14 | 265.80 / 269.09 | 33.71 / 33.15 | 843.7 / 929.9 |
| [J1936+3710](target17.json) | 479 | 12,759,725 | 463.37 / 464.01 | 59.87 / 59.86 | 463.44 / 464.07 | 59.88 / 59.87 | 842.0 / 928.2 |
| [J0113+2257](target18.json) | 342 | 12,089,349 | 376.09 / 379.32 | 47.39 / 46.29 | 376.15 / 379.39 | 47.40 / 46.30 | 801.9 / 884.1 |
| [J0538+1953](target19.json) | 215 | 13,483,935 | 460.45 / 456.18 | 62.36 / 63.72 | 460.52 / 456.25 | 62.37 / 63.73 | 885.4 / 976.4 |
| [J0722-1839](target20.json) | 306 | 13,255,956 | 475.92 / 475.38 | 59.06 / 59.14 | 475.99 / 475.46 | 59.07 / 59.14 | 871.5 / 961.3 |
| [J0935+1619](target21.json) | 123 | 13,528,779 | 241.56 / 241.08 | 25.81 / 26.42 | 241.59 / 241.11 | 25.81 / 26.42 | 888.6 / 980.1 |
| [NZ Boo](target22.json) | 559 | 13,379,673 | 479.30 / 487.21 | 63.63 / 63.94 | 479.37 / 487.29 | 63.64 / 63.96 | 879.4 / 969.0 |
| [OV Boo](target23.json) | 730 | 13,297,178 | 431.84 / 423.46 | 54.21 / 52.72 | 431.90 / 423.52 | 54.22 / 52.73 | 875.0 / 964.0 |
| [Gaia14aae](target24.json) | 909 | 13,234,023 | 472.73 / 493.93 | 67.17 / 67.11 | 472.80 / 494.02 | 67.18 / 67.12 | 870.6 / 959.4 |
| [J1901+5309](target25.json) | 1674 | 13,433,326 | 601.49 / 585.52 | 82.49 / 82.16 | 601.58 / 585.62 | 82.50 / 82.17 | 882.0 / 973.1 |
| [WZ Sge](target26.json) | 471 | 12,718,408 | 285.07 / 286.78 | 36.35 / 38.02 | 285.11 / 286.81 | 36.35 / 38.02 | 840.1 / 925.3 |
| [J1539+5027](target27.json) | 512 | 13,421,496 | 516.39 / 516.59 | 64.21 / 64.59 | 516.47 / 516.67 | 64.22 / 64.60 | 881.5 / 972.2 |
| [J1749+0924](target28.json) | 292 | 12,318,294 | 390.08 / 401.17 | 50.28 / 48.17 | 390.14 / 401.24 | 50.29 / 48.18 | 815.5 / 899.1 |
| [J1905+3134](target29.json) | 749 | 12,907,521 | 518.45 / 518.74 | 69.12 / 68.93 | 518.53 / 518.83 | 69.13 / 68.95 | 850.8 / 938.1 |
| [J1946+3203](target30.json) | 653 | 12,885,693 | 509.93 / 502.82 | 68.21 / 67.50 | 510.01 / 502.89 | 68.23 / 67.50 | 849.3 / 936.6 |
| [J2029+1534](target31.json) | 174 | 11,438,580 | 226.66 / 227.50 | 26.35 / 25.01 | 226.69 / 227.54 | 26.35 / 25.02 | 763.2 / 841.0 |
| [J2055+4651](target32.json) | 790 | 13,285,213 | 533.77 / 533.15 | 72.19 / 71.50 | 533.84 / 533.22 | 72.20 / 71.51 | 873.4 / 963.1 |

[Source revision](https://github.com/BowangLan/rastropy/tree/61d7e068c9e2af87f06fa2e6cba9cbe0d26eadfd) · [Runner 1](https://github.com/BowangLan/rastropy/actions/runs/50661074506/job/156323751822) · [Runner 2](https://github.com/BowangLan/rastropy/actions/runs/50661074506/job/156323751562) · [Runner 3](https://github.com/BowangLan/rastropy/actions/runs/50661074506/job/156323751747) · [Runner 4](https://github.com/BowangLan/rastropy/actions/runs/50661074506/job/156323751793) · [Runner 5](https://github.com/BowangLan/rastropy/actions/runs/50661074506/job/156323751814)
