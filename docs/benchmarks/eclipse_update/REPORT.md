# Forecasts from two local eclipse fits

[Study plan](METHOD.md) · [All 99 predictions](predictions.csv) · [Timing visits](visits.csv) · [Two fits per star](fits.csv)

## Does the updated window select fainter observations?

The mean change in contrast was **+0.2847** over 33 known binaries. Adding 2020–23 data raised the score on **22**, lowered it on **9** and left **2** unchanged. On the 24 stars with at least five points inside and five outside both predicted windows, the mean change was **+0.3262**.

We score each star on its own 2024–25 detections. A score of +1 means every observation inside the predicted eclipse was fainter than every one outside. A score of −1 means every comparison went the other way. Equal magnitudes contribute zero. The all-star average assigns zero to an ineligible prediction. A change can reflect a difference in coverage as well as brightness.

| Prediction | Mean contrast | Eligible / 33 | Positive / 33 | Phase test / 33 | Period matches / 15 |
|---|---:|---:|---:|---:|---:|
| Original | +0.3102 | 29 | 23 | 0 | 5 |
| Refined | +0.2530 | 30 | 21 | 0 | 5 |
| Updated | +0.5376 | 27 | 23 | 0 | 5 |

The original prediction uses the first maximum of the two full discovery grids. The refined and updated fits both search at 64 times the frequency density in one neighborhood of that same maximum. Only the updated fit uses additional dates. A period match is within one original frequency step of the published value for an in-range binary in Keller Table 1. Its phase can still be wrong.

| End minus start | Mean | Higher | Equal | Lower | Eligible in both | Mean on those stars |
|---|---:|---:|---:|---:|---:|---:|
| Updated − refined | +0.2847 | 22 | 2 | 9 | 24 | +0.3262 |
| Refined − original | -0.0572 | 10 | 5 | 18 | 28 | -0.0780 |
| Updated − original | +0.2275 | 18 | 4 | 11 | 25 | +0.2639 |

| Change | Period matches gained | Period matches lost |
|---|---|---|
| Refined → updated | J1100+5210 · J1644+2434 · J1724+6044 | J1637+4917 · J1844+4857 · J2219+5628 |
| Original → refined | J1844+4857 | J1724+6044 |
| Original → updated | J1100+5210 · J1644+2434 | J1637+4917 · J2219+5628 |

## All forecasts in catalog order

Dashes mark forecasts with inadequate coverage or duration. The difference uses the all-star convention. The last two columns give the number of evaluation observations inside each prediction and the period matches in the primary set. O, R and U refer to original, refined and updated in that order.

| Star | Original | Refined | Updated | Updated − refined | Inside O / R / U | Period matches |
|---|---:|---:|---:|---:|---:|---|
| J1637+4917 | — | — | +0.9531 | +0.9531 | 4 / 4 / 9 | O R |
| J0219+4623 | +0.6657 | +0.6252 | +1.0000 | +0.3748 | 10 / 9 / 5 | None |
| J2212+5347 | +0.9881 | +0.6922 | +0.9881 | +0.2959 | 5 / 8 / 5 | None |
| J1356+5705 | — | — | +1.0000 | +1.0000 | 3 / 3 / 5 | None |
| J1747+5529 | +0.9920 | +0.9605 | +0.9886 | +0.0280 | 10 / 12 / 12 | O R U |
| J2048+1930 | -0.0130 | -0.0107 | +0.8345 | +0.8452 | 41 / 40 / 41 | None |
| J1758+7642 | — | -0.3231 | — | +0.3231 | 3 / 8 / 3 | O R U |
| J0609+3652 | +0.3563 | +0.4381 | +0.9994 | +0.5614 | 9 / 7 / 11 | None |
| J1100+5210 | +0.4386 | +0.4386 | — | -0.4386 | 5 / 5 / 1 | U |
| J1513+7037 | +0.0665 | +0.0665 | +0.0080 | -0.0585 | 232 / 232 / 215 | None |
| J1844+4857 | +0.3965 | +0.6971 | — | -0.6971 | 13 / 15 / 3 | R |
| J1644+2434 | +0.0617 | -0.0947 | +0.9981 | +1.0928 | 14 / 14 / 7 | U |
| J2036+5506 | +0.2540 | +0.3425 | +0.9898 | +0.6473 | 28 / 25 / 25 | None |
| J2219+5628 | +0.2085 | +0.0314 | — | -0.0314 | 7 / 6 / 2 | O R |
| J1724+6044 | — | +0.3093 | — | -0.3093 | 1 / 13 / 1 | O U |
| J2131+4654 | -0.0941 | -0.2117 | +0.3931 | +0.6048 | 36 / 19 / 20 | Outside group |
| J1920+2722 | +0.1350 | +0.0785 | -0.2473 | -0.3259 | 26 / 28 / 24 | Outside group |
| J1936+3710 | +0.0013 | -0.0071 | — | +0.0071 | 21 / 19 / 1 | Outside group |
| J0113+2257 | +0.8474 | +0.8007 | +0.9992 | +0.1986 | 22 / 21 / 21 | Outside group |
| J0538+1953 | +0.0407 | +0.0089 | +0.0089 | +0.0000 | 240 / 240 / 240 | Outside group |
| J0722-1839 | -0.3100 | — | +0.7598 | +0.7598 | 8 / 3 / 9 | Outside group |
| J0935+1619 | -0.3144 | -0.3144 | +0.9611 | +1.2755 | 25 / 25 / 22 | Outside group |
| NZ\_Boo | +0.9953 | +1.0000 | +1.0000 | +0.0000 | 8 / 9 / 9 | Outside group |
| OV\_Boo | +1.0000 | +0.9984 | +1.0000 | +0.0016 | 15 / 17 / 17 | Outside group |
| Gaia14aae | +0.6129 | +0.9994 | +1.0000 | +0.0006 | 21 / 14 / 13 | Outside group |
| J1901+5309 | +0.9582 | +0.1282 | +0.9936 | +0.8654 | 16 / 17 / 18 | Outside group |
| WZ\_Sge | -0.2439 | -0.4695 | +0.8405 | +1.3100 | 72 / 73 / 75 | Outside group |
| J1539+5027 | +0.3004 | -0.2974 | -0.3560 | -0.0586 | 58 / 63 / 54 | Outside group |
| J1749+0924 | +0.0763 | +0.0603 | -0.0058 | -0.0661 | 266 / 263 / 244 | Outside group |
| J1905+3134 | +0.1288 | +0.1614 | +0.1472 | -0.0142 | 203 / 196 / 201 | Outside group |
| J1946+3203 | +0.7722 | +0.4240 | +0.5321 | +0.1081 | 158 / 180 / 161 | Outside group |
| J2029+1534 | -0.0299 | -0.1470 | -0.0115 | +0.1355 | 147 / 135 / 137 | Outside group |
| J2055+4651 | +0.9450 | +0.9617 | +0.9676 | +0.0058 | 133 / 126 / 125 | Outside group |

## Independent checks on the evaluation data

We used 9,656 observations. A window must have a positive centered magnitude rank sum and enough coverage. We hold its duration fixed and rotate its center around the cycle. At most **1/1,980** of the cycle may yield equally strong or stronger evidence. The [phase calculation](../eclipse_selection/phases.py) integrates intervals with integer lengths after encoding the binary64 residues exactly. There was no optimization of phase on these data. Counts below are exclusive.

| Prediction | Invalid duration | Coverage | Zero or negative | Rotation fraction too high | Passed | Passing stars |
|---|---:|---:|---:|---:|---:|---|
| Original | 0 | 4 | 6 | 23 | 0 | — |
| Refined | 0 | 3 | 9 | 21 | 0 | — |
| Updated | 0 | 6 | 4 | 23 | 0 | — |

| Prediction | Magnitude pairs | Tied pairs | Initial cuts | Final cuts | Both |
|---|---:|---:|---:|---:|---:|
| Original | 233,459 | 2 | 29 | 25 | 24 |
| Refined | 233,206 | 2 | 29 | 25 | 24 |
| Updated | 224,238 | 4 | 30 | 24 | 23 |

Pair totals include windows with too few detections for a score. None of the cuts removes a target here. For each detection, twice its midrank minus N+1 equals its signed wins over all other detections. Summing over in-window detections cancels their comparisons with each other. This proves equality with the direct inside-versus-outside count, including ties. We independently count every pair and require exact agreement on the integer numerator. Differences, signs and means use rational arithmetic before presentation.

The phase test assumes a uniform relative phase. Cadence, nondetections, aliases, source selection and stellar evolution all limit interpretation. This exploratory follow-up uses known labels and the same archival responses as the earlier analysis. Its detection counts cannot establish survey completeness or a false-alarm rate. See the [selection and limitations](METHOD.md).

## Could the phase test have passed?

This additional diagnostic keeps the original pass rule. Fix the observation times and eclipse window. Give every in-window point the same faint magnitude and every other point the same brighter magnitude. The resulting rotation fraction is the [lowest possible for that window](../PHASE.md). We checked it independently by intersecting the allowed arcs for every observation.

| Forecast | Too few points or invalid window | Timing alone rules out a pass | Pass possible | Actual passes |
|---|---:|---:|---:|---:|
| Original | 4 | 28 | 1 | 0 |
| Refined | 3 | 29 | 1 | 0 |
| Updated | 6 | 26 | 1 | 0 |

Pass possible means some assignment of magnitudes could pass on these dates. It gives no probability for a physical eclipse. This check does not change the observed tests or the denominator.

## How long do the 66 fits take?

Each visit reads the same two photometry files and discovery indices, validates the data, computes both local fits and writes the same CSV. These measurements include the masks and scope overhead. The global search, extra comparisons against Astropy and later photometry evaluation are separate.

| Clock | Astropy | Rastropy | Seconds saved in paired rounds [95%] | Qualified speedup [95%] |
|---|---:|---:|---:|---:|
| CPU | 67.916 s | 5.774 s | Withheld | Withheld |
| Elapsed | 67.924 s | 5.775 s | Withheld | Withheld |

The table gives medians. Ratios and differences are calculated within each matched round. The intervals use 10,000 paired bootstrap draws of eight rounds after the complete warmup. These describe repetitions of this workload on one host. We withhold a speed claim unless both repeat checks stay in [0.95, 1.05]. Peak process RSS includes verification and the warmup.

| Method | CPU repeat | CPU primary / repeat | Elapsed repeat | Elapsed ratio | Peak MiB primary / repeat |
|---|---:|---:|---:|---:|---:|
| Astropy | 68.128 s | 1.003 [0.982, 1.025] | 68.135 s | 1.003 [0.982, 1.025] | 124.4 / 124.4 |
| Rastropy | 5.592 s | 1.020 [1.001, 1.056] | 5.593 s | 1.020 [1.001, 1.056] | 124.4 / 124.6 |

One logical CPU on AMD EPYC 9V45 96-Core Processor. CPython 3.12.16, NumPy 2.5.5, Astropy 7.2.4 and the [public x86-64 wheel](../../wheels.md). See the [job](https://github.com/BowangLan/rastropy/actions/runs/50714472703/job/156492312336), [measured source](https://github.com/BowangLan/rastropy/tree/ba5b0c8da8e68d42647a3ec9f4f03066840dee7e), [raw record](updated.json) and [independent verifier](verify.py).

On each visit we checked 1,597,506 periods and 3,870 maximum-power positions. There were 0 no-fit trials. Of 66 calls to the public scope, 0 delegated the whole call. The [no-fit rule](../eclipse_selection/completion/README.md) compares every defined field and the invalid locations while excluding uninitialized bytes. All visits agreed on the defined results, first maxima, ordered exposure membership and CSV bytes. This is empirical evidence for these data and builds. It establishes neither universal numerical parity nor physical correctness.
