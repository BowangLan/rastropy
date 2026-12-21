# How well did each search predict later dimming?

[Overview](README.md) · [Study plan](METHOD.md) · [132 predictions](full.csv) · [132 paired changes](changes.csv) · [Numerical summary](summary.json)

We used **45,673 later ZTF detections** to test the period, duration and center returned by each earlier search. All four forecasts for a star used the same later dates and magnitudes. We fixed the eclipse windows before checking later brightness. We did not refit them here.

## Which predicted windows contained fainter observations?

The contrast is the fraction of inside–outside pairs with a fainter point inside, minus the fraction with a brighter point inside. A tie contributes zero. Each binary counts once in the mean. The error choice applies to the original fit only. A larger positive contrast means stronger separation by brightness.

| Discovery setting | Mean contrast | Positive | Zero or negative | Phase passes |
|---|---:|---:|---:|---:|
| Likelihood · equal weights | 0.450620 | 27 | 6 | 0 |
| Depth SNR · equal weights | 0.509944 | 29 | 4 | 0 |
| Likelihood · reported errors | 0.349287 | 22 | 11 | 0 |
| Depth SNR · reported errors | 0.497764 | 29 | 4 | 0 |

The main comparison changes the objective while keeping equal weights. The other rows are secondary. Compare the two predictions for each star using the exact pair counts before displaying rounded changes.

| Comparison | Mean change | Higher | Lower | Same | Changed fits | Discovery masks changed | Later masks changed |
|---|---:|---:|---:|---:|---:|---:|---:|
| Likelihood → SNR, equal weights | +0.059324 | 8 | 4 | 21 | 12 | 12 | 12 |
| Likelihood → SNR, reported errors | +0.148477 | 11 | 6 | 16 | 17 | 16 | 17 |
| Equal → errors, likelihood | −0.101333 | 10 | 13 | 10 | 23 | 20 | 23 |
| Equal → errors, SNR | −0.012180 | 10 | 10 | 13 | 20 | 16 | 20 |

A changed fit has a different period, duration or center. Two different fits can select the same observations at one set of dates and different observations years later.

## What happened to J1513+7037?

The initial variability screen would have excluded this system. All four predictions use 1,612 later observations. A match means the first peak fell within one original frequency step.

| Discovery setting | Period (days) | Match | Inside | Contrast | Best possible phase fraction | Observed fraction |
|---|---:|---|---:|---:|---:|---:|
| Likelihood · equal weights | 0.010398512 | No | 1,215 | +0.018 | 0.001192 | 0.307824 |
| Depth SNR · equal weights | 0.068823772 | Yes | 41 | +0.655 | 0.000387 | 0.044415 |
| Likelihood · reported errors | 0.010294341 | No | 1,228 | −0.050 | 0.000115 | No dimming |
| Depth SNR · reported errors | 0.010189788 | No | 1,232 | −0.005 | 0.000223 | No dimming |

Only the equal-weight SNR solution matched. Its predicted dip selected fainter observations. Even perfect dimming in that window would miss the phase threshold on the dates we have. For the two weighted solutions the timing allowed a pass, but the observations showed no net dimming.

## Could the phase test have passed?

This additional diagnostic keeps the original pass rule. Fix the observation times and eclipse window. Give every in-window point the same faint magnitude and every other point the same brighter magnitude. The resulting rotation fraction is the [lowest possible for that window](../PHASE.md). We checked it independently by intersecting the allowed arcs for every observation.

| Forecast | Too few points or invalid window | Timing alone rules out a pass | Pass possible | Actual passes |
|---|---:|---:|---:|---:|
| Likelihood · equal weights | 0 | 25 | 8 | 0 |
| Depth SNR · equal weights | 0 | 26 | 7 | 0 |
| Likelihood · reported errors | 0 | 26 | 7 | 0 |
| Depth SNR · reported errors | 0 | 23 | 10 | 0 |

Pass possible means some assignment of magnitudes could pass on these dates. It gives no probability for a physical eclipse. This check does not change the observed tests or the denominator.

Rotate the window through one complete cycle. The phase fraction is the share of the cycle with an equally strong or stronger positive [standardized rank statistic](../eclipse_selection/phases.py). A pass needs a positive contrast, five points on each side and a fraction at most **1/2,640** (0.0003788). The smallest measured fraction was 0.0021246 for NZ_Boo.

A count of 132 predictions describes **33 stars**. In an additional check we found 77 distinct fitted windows and 77 distinct later masks, counting each star separately. The cutoff still uses all 132. For 17 stars the dates alone ruled out a pass for all four settings. For 2 stars every setting could in principle pass.

## Would the discovery cuts change the conclusion?

Each entry counts forecasts after the indicated cuts. Eligible means at least five later points on each side of the window. All 132 original predictions remain in the primary result.

| Discovery setting | Cuts | Retained | Eligible | Pass possible | Passed |
|---|---|---:|---:|---:|---:|
| Likelihood · equal weights | None | 33 | 33 | 8 | 0 |
| Likelihood · equal weights | Initial | 29 | 29 | 6 | 0 |
| Likelihood · equal weights | Post-search | 25 | 25 | 7 | 0 |
| Likelihood · equal weights | Both | 24 | 24 | 6 | 0 |
| Depth SNR · equal weights | None | 33 | 33 | 7 | 0 |
| Depth SNR · equal weights | Initial | 29 | 29 | 6 | 0 |
| Depth SNR · equal weights | Post-search | 31 | 31 | 7 | 0 |
| Depth SNR · equal weights | Both | 27 | 27 | 6 | 0 |
| Likelihood · reported errors | None | 33 | 33 | 7 | 0 |
| Likelihood · reported errors | Initial | 29 | 29 | 5 | 0 |
| Likelihood · reported errors | Post-search | 17 | 17 | 4 | 0 |
| Likelihood · reported errors | Both | 17 | 17 | 4 | 0 |
| Depth SNR · reported errors | None | 33 | 33 | 10 | 0 |
| Depth SNR · reported errors | Initial | 29 | 29 | 8 | 0 |
| Depth SNR · reported errors | Post-search | 27 | 27 | 8 | 0 |
| Depth SNR · reported errors | Both | 24 | 24 | 7 | 0 |

## All 33 systems

Contrasts use all later observations. The last column counts how many of the four settings could have passed given the dates alone.

| Source | Later detections | Likelihood | SNR | Weighted likelihood | Weighted SNR | Could pass |
|---|---:|---:|---:|---:|---:|---:|
| J1637+4917 | 3,032 | −0.080 | −0.080 | +0.289 | +0.289 | 4 |
| J0219+4623 | 971 | +0.667 | +0.667 | −0.020 | +0.667 | 3 |
| J2212+5347 | 841 | +0.995 | +0.995 | +0.995 | +0.995 | 0 |
| J1356+5705 | 3,107 | +0.917 | +0.917 | +0.917 | +0.917 | 0 |
| J1747+5529 | 1,357 | +0.980 | +0.980 | +0.029 | −0.015 | 1 |
| J2048+1930 | 1,161 | +0.200 | +0.200 | −0.017 | −0.200 | 1 |
| J1758+7642 | 1,498 | +0.996 | +0.996 | +0.996 | +0.996 | 0 |
| J0609+3652 | 1,677 | +0.461 | +0.461 | +0.585 | +0.585 | 0 |
| J1100+5210 | 1,113 | +0.442 | +0.442 | +0.440 | +0.440 | 2 |
| J1513+7037 | 1,612 | +0.018 | +0.655 | −0.050 | −0.005 | 2 |
| J1844+4857 | 1,151 | +0.520 | +0.520 | +0.799 | +0.799 | 0 |
| J1644+2434 | 2,075 | +0.154 | +0.154 | +0.154 | +0.154 | 0 |
| J2036+5506 | 955 | +0.561 | +0.561 | −0.016 | +0.561 | 0 |
| J2219+5628 | 842 | +0.126 | +0.126 | +0.023 | +0.306 | 0 |
| J1724+6044 | 2,108 | +0.925 | +0.925 | −0.013 | +0.925 | 3 |
| J2131+4654 | 1,482 | +0.200 | +0.055 | +0.554 | +0.554 | 0 |
| J1920+2722 | 1,208 | −0.044 | −0.044 | −0.011 | −0.011 | 2 |
| J1936+3710 | 1,026 | −0.047 | −0.047 | +0.111 | +0.111 | 2 |
| J0113+2257 | 1,254 | +0.948 | +0.992 | +0.948 | +0.927 | 1 |
| J0538+1953 | 362 | +0.019 | +0.241 | +0.062 | +0.019 | 0 |
| J0722-1839 | 386 | +0.344 | +0.344 | +0.344 | +0.344 | 0 |
| J0935+1619 | 905 | −0.003 | +0.659 | −0.008 | +0.518 | 0 |
| NZ_Boo | 1,382 | +0.969 | +0.969 | −0.021 | +0.940 | 1 |
| OV_Boo | 2,006 | +0.995 | +0.995 | +0.995 | +0.995 | 4 |
| Gaia14aae | 2,330 | +0.597 | +0.597 | +0.999 | +0.999 | 0 |
| J1901+5309 | 2,528 | +0.984 | +0.751 | +0.762 | +0.762 | 3 |
| WZ_Sge | 1,097 | +0.246 | +0.246 | +0.246 | +0.198 | 0 |
| J1539+5027 | 808 | +0.149 | +0.212 | −0.159 | +0.212 | 0 |
| J1749+0924 | 1,246 | +0.031 | −0.073 | −0.058 | +0.056 | 1 |
| J1905+3134 | 1,033 | −0.022 | +0.639 | +0.009 | +0.639 | 1 |
| J1946+3203 | 1,209 | +0.750 | +0.583 | +0.750 | +0.583 | 0 |
| J2029+1534 | 674 | −0.026 | +0.250 | −0.026 | +0.250 | 0 |
| J2055+4651 | 1,237 | +0.899 | +0.941 | +0.918 | +0.918 | 1 |

These are [known variables](../keller_sample/README.md). The later observations were used in other exploratory analyses. A uniform shift in phase is a model. Nonuniform cadence, calibration changes, detection limits, aliases, correlated noise or a changing ephemeris can affect this comparison. A missed threshold does not rule out an eclipse. The original frequency test and these later checks answer different questions.
