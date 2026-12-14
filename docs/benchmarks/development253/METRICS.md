# Timing tables

A and B use stock Astropy. C changes the import to Rastropy. D puts original
Astropy calls in the time scope. E manually deduplicates scalar input with
NumPy and expands only the final MJD column. Each pair divides the first
median by the second. Intervals use 20,000 paired bootstrap draws.
See the [design](design.md) for the precise timing boundaries and decision rules.
Ratios and decisions use unrounded values. A/B is the repeatability check.
The 100× screen applies to A/C and A/D only. The samples overlap.

## File open through TDB MJD

Median milliseconds across ten rounds.

| Sample | A | B | C | D | E |
| --- | ---: | ---: | ---: | ---: | ---: |
| medium | 2209.1023 | 2300.5951 | 18.3967 | 19.1344 | 20.2523 |
| large | 15434.0679 | 15465.2186 | 48.1281 | 43.5764 | 69.1629 |
| super | 98486.8719 | 98230.5101 | 554.2411 | 541.6510 | 842.9439 |
| events | 636.6020 | 633.0677 | 636.6762 | 641.4464 | 657.0066 |

| Sample | Stock A/B | Stable |
| --- | --- | --- |
| medium | 0.960× [0.831, 1.082] | no |
| large | 0.998× [0.964, 1.081] | no |
| super | 1.003× [0.967, 1.044] | yes |
| events | 1.006× [0.928, 1.167] | no |

| Sample | Pair | Ratio and 95% interval |
| --- | --- | --- |
| medium | A/C | 120.081× [103.853, 132.002] faster |
| medium | A/D | 115.452× [85.651, 124.129] faster |
| medium | C/D | 0.961× [0.713, 1.010] inconclusive |
| medium | A/E | 109.079× [68.908, 122.461] faster |
| medium | E/C | 1.101× [1.026, 1.550] faster |
| medium | E/D | 1.058× [0.813, 1.385] inconclusive |
| large | A/C | 320.687× [270.897, 356.675] faster |
| large | A/D | 354.184× [264.626, 365.759] faster |
| large | C/D | 1.104× [0.801, 1.253] inconclusive |
| large | A/E | 223.155× [211.892, 240.209] faster |
| large | E/C | 1.437× [1.200, 1.635] faster |
| large | E/D | 1.587× [1.170, 1.684] faster |
| super | A/C | 177.697× [158.428, 203.111] **passes 100×** |
| super | A/D | 181.827× [164.453, 203.683] **passes 100×** |
| super | C/D | 1.023× [0.868, 1.205] inconclusive |
| super | A/E | 116.837× [87.640, 135.912] faster |
| super | E/C | 1.521× [1.261, 2.021] faster |
| super | E/D | 1.556× [1.316, 1.999] faster |
| events | A/C | 1.000× [0.942, 1.111] inconclusive |
| events | A/D | 0.992× [0.898, 1.089] inconclusive |
| events | C/D | 0.993× [0.908, 1.052] inconclusive |
| events | A/E | 0.969× [0.924, 1.087] inconclusive |
| events | E/C | 1.032× [0.918, 1.093] inconclusive |
| events | E/D | 1.024× [0.893, 1.087] inconclusive |

## In-memory column through TDB MJD

Median milliseconds across ten rounds.

| Sample | A | B | C | D | E |
| --- | ---: | ---: | ---: | ---: | ---: |
| medium | 2193.3037 | 2293.9878 | 12.0723 | 12.9387 | 13.7936 |
| large | 15427.2738 | 15459.2447 | 38.9383 | 37.4407 | 62.2102 |
| super | 98437.4082 | 98173.5017 | 459.3923 | 457.1191 | 704.0048 |
| events | 620.5306 | 617.8837 | 616.5185 | 616.7922 | 640.3323 |

| Sample | Stock A/B | Stable |
| --- | --- | --- |
| medium | 0.956× [0.830, 1.077] | no |
| large | 0.998× [0.964, 1.081] | no |
| super | 1.003× [0.967, 1.045] | yes |
| events | 1.004× [0.930, 1.092] | no |

| Sample | Pair | Ratio and 95% interval |
| --- | --- | --- |
| medium | A/C | 181.680× [157.297, 202.358] faster |
| medium | A/D | 169.515× [131.584, 189.700] faster |
| medium | C/D | 0.933× [0.705, 1.038] inconclusive |
| medium | A/E | 159.009× [114.056, 175.917] faster |
| medium | E/C | 1.143× [1.057, 1.406] faster |
| medium | E/D | 1.066× [0.775, 1.286] inconclusive |
| large | A/C | 396.198× [356.182, 434.340] faster |
| large | A/D | 412.046× [351.891, 424.866] faster |
| large | C/D | 1.040× [0.893, 1.086] inconclusive |
| large | A/E | 247.986× [234.239, 263.450] faster |
| large | E/C | 1.598× [1.371, 1.770] faster |
| large | E/D | 1.662× [1.370, 1.773] faster |
| super | A/C | 214.277× [197.473, 233.774] **passes 100×** |
| super | A/D | 215.343× [189.673, 234.637] **passes 100×** |
| super | C/D | 1.005× [0.894, 1.097] inconclusive |
| super | A/E | 139.825× [99.060, 161.390] faster |
| super | E/C | 1.532× [1.332, 2.100] faster |
| super | E/D | 1.540× [1.334, 2.083] faster |
| events | A/C | 1.007× [0.944, 1.060] inconclusive |
| events | A/D | 1.006× [0.893, 1.066] inconclusive |
| events | C/D | 1.000× [0.883, 1.061] inconclusive |
| events | A/E | 0.969× [0.924, 1.087] inconclusive |
| events | E/C | 1.039× [0.915, 1.116] inconclusive |
| events | E/D | 1.038× [0.890, 1.093] inconclusive |

## First access to Time.tdb

Median milliseconds across ten rounds.

| Sample | A | B | C | D |
| --- | ---: | ---: | ---: | ---: |
| medium | 2174.1387 | 2276.3592 | 8.4158 | 8.8010 |
| large | 15314.4575 | 15345.9973 | 23.6883 | 24.0019 |
| super | 94721.8128 | 94502.7074 | 272.9093 | 296.4435 |
| events | 617.4783 | 615.4213 | 613.5995 | 614.1758 |

| Sample | Stock A/B | Stable |
| --- | --- | --- |
| medium | 0.955× [0.827, 1.076] | no |
| large | 0.998× [0.964, 1.081] | no |
| super | 1.002× [0.967, 1.040] | yes |
| events | 1.003× [0.930, 1.083] | no |

| Sample | Pair | Ratio and 95% interval |
| --- | --- | --- |
| medium | A/C | 258.341× [220.877, 284.117] faster |
| medium | A/D | 247.033× [207.670, 274.993] faster |
| medium | C/D | 0.956× [0.799, 1.070] inconclusive |
| large | A/C | 646.498× [597.430, 686.883] faster |
| large | A/D | 638.053× [534.930, 665.623] faster |
| large | C/D | 0.987× [0.863, 1.068] inconclusive |
| super | A/C | 347.082× [299.931, 375.062] **passes 100×** |
| super | A/D | 319.527× [278.841, 380.600] **passes 100×** |
| super | C/D | 0.921× [0.801, 1.240] inconclusive |
| events | A/C | 1.006× [0.946, 1.055] inconclusive |
| events | A/D | 1.005× [0.896, 1.067] inconclusive |
| events | C/D | 0.999× [0.885, 1.060] inconclusive |

## Time construction and scope entry

Median milliseconds across ten rounds.

| Sample | A | B | C | D |
| --- | ---: | ---: | ---: | ---: |
| medium | 17.4896 | 15.3285 | 2.2848 | 2.4330 |
| large | 102.8076 | 98.6714 | 8.9616 | 8.9635 |
| super | 3683.5255 | 3425.9960 | 43.9567 | 44.8207 |
| events | 2.4781 | 2.5040 | 2.6800 | 2.5776 |

| Sample | Stock A/B | Stable |
| --- | --- | --- |
| medium | 1.141× [0.774, 1.284] | no |
| large | 1.042× [0.856, 1.156] | no |
| super | 1.075× [0.888, 1.272] | no |
| events | 0.990× [0.818, 1.177] | no |

| Sample | Pair | Ratio and 95% interval |
| --- | --- | --- |
| medium | A/C | 7.655× [6.861, 10.237] inconclusive |
| medium | A/D | 7.189× [6.278, 8.043] inconclusive |
| medium | C/D | 0.939× [0.631, 0.995] inconclusive |
| large | A/C | 11.472× [8.456, 13.953] faster |
| large | A/D | 11.470× [9.725, 13.385] faster |
| large | C/D | 1.000× [0.912, 1.172] inconclusive |
| super | A/C | 83.799× [63.885, 98.867] inconclusive |
| super | A/D | 82.184× [64.472, 91.118] inconclusive |
| super | C/D | 0.981× [0.809, 1.210] inconclusive |
| events | A/C | 0.925× [0.689, 1.164] inconclusive |
| events | A/D | 0.961× [0.754, 1.231] inconclusive |
| events | C/D | 1.040× [0.822, 1.371] inconclusive |

## Opening and reading data

Median milliseconds across ten rounds.

| Sample | A | B | C | D | E |
| --- | ---: | ---: | ---: | ---: | ---: |
| medium | 6.5570 | 5.9009 | 6.1156 | 6.5992 | 6.0827 |
| large | 6.2142 | 6.3067 | 6.2382 | 6.0593 | 6.0982 |
| super | 54.5540 | 59.0667 | 86.8007 | 87.3901 | 120.0530 |
| events | 15.5667 | 15.8028 | 16.3947 | 16.6945 | 15.9833 |

| Sample | Stock A/B | Stable |
| --- | --- | --- |
| medium | 1.111× [0.920, 1.462] | no |
| large | 0.985× [0.883, 1.602] | no |
| super | 0.924× [0.455, 2.207] | no |
| events | 0.985× [0.879, 1.455] | no |

| Sample | Pair | Ratio and 95% interval |
| --- | --- | --- |
| medium | A/C | 1.072× [0.922, 1.415] inconclusive |
| medium | A/D | 0.994× [0.800, 1.349] inconclusive |
| medium | C/D | 0.927× [0.721, 1.032] inconclusive |
| medium | A/E | 1.078× [0.725, 1.357] inconclusive |
| medium | E/C | 0.995× [0.898, 1.530] inconclusive |
| medium | E/D | 0.922× [0.801, 1.257] inconclusive |
| large | A/C | 0.996× [0.423, 1.553] inconclusive |
| large | A/D | 1.026× [0.712, 1.429] inconclusive |
| large | C/D | 1.030× [0.578, 2.336] inconclusive |
| large | A/E | 1.019× [0.884, 1.411] inconclusive |
| large | E/C | 0.978× [0.420, 1.470] inconclusive |
| large | E/D | 1.006× [0.670, 1.382] inconclusive |
| super | A/C | 0.628× [0.439, 1.442] inconclusive |
| super | A/D | 0.624× [0.441, 1.862] inconclusive |
| super | C/D | 0.993× [0.436, 2.131] inconclusive |
| super | A/E | 0.454× [0.404, 1.154] inconclusive |
| super | E/C | 1.383× [0.665, 2.502] inconclusive |
| super | E/D | 1.374× [0.810, 2.445] inconclusive |
| events | A/C | 0.949× [0.903, 1.457] inconclusive |
| events | A/D | 0.932× [0.713, 1.392] inconclusive |
| events | C/D | 0.982× [0.742, 1.081] inconclusive |
| events | A/E | 0.974× [0.883, 1.417] inconclusive |
| events | E/C | 0.975× [0.911, 1.192] inconclusive |
| events | E/D | 0.957× [0.730, 1.060] inconclusive |

## Process resources

Median total CPU time in milliseconds. Peak RSS is the cumulative high
water mark of the measuring process in MiB, including validation and earlier runs.
These figures cannot isolate memory usage by implementation.

| Sample | A | B | C | D | E | Peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| medium | 2188.5829 | 2299.3199 | 18.4089 | 19.1464 | 20.2667 | 154.36 |
| large | 15425.8490 | 15403.5975 | 48.1452 | 43.5886 | 69.1453 | 232.29 |
| super | 98435.4256 | 98175.4738 | 554.0214 | 540.8943 | 838.6804 | 742.04 |
| events | 636.4871 | 632.8312 | 636.5448 | 641.3841 | 656.9087 | 742.04 |

## Direct comparison with development 252

Separate serial workers run the local import in twelve balanced rounds.
Old A and B are independent processes with the previous wheel.
C uses the current wheel. Times are medians in milliseconds.
The output window starts after conversion and ends when the float
column has been produced. See the [design](design.md) for the controls.
All direction labels describe the new build relative to the old one.

### File open through TDB MJD

| Sample | Old A | Old B | New C | A/B | A/C | B/C |
| --- | ---: | ---: | ---: | --- | --- | --- |
| medium | 17.4674 | 17.4333 | 13.9069 | 1.002× [0.918, 1.143] | 1.256× [1.153, 1.459] faster | 1.254× [1.149, 1.386] faster |
| large | 79.1464 | 86.6548 | 44.2859 | 0.913× [0.836, 1.000] | 1.787× [1.534, 1.949] inconclusive | 1.957× [1.663, 2.135] inconclusive |
| super | 898.7994 | 919.6297 | 459.7619 | 0.977× [0.876, 1.086] | 1.955× [1.684, 2.189] faster | 2.000× [1.723, 2.314] faster |
| events | 610.5400 | 649.7014 | 626.8727 | 0.940× [0.880, 0.993] | 0.974× [0.939, 1.035] inconclusive | 1.036× [0.996, 1.104] inconclusive |

### In-memory column through TDB MJD

| Sample | Old A | Old B | New C | A/B | A/C | B/C |
| --- | ---: | ---: | ---: | --- | --- | --- |
| medium | 12.0363 | 11.5942 | 7.6783 | 1.038× [0.879, 1.180] | 1.568× [1.350, 1.759] faster | 1.510× [1.303, 1.655] faster |
| large | 72.9381 | 80.5616 | 38.6225 | 0.905× [0.850, 0.993] | 1.888× [1.628, 2.083] inconclusive | 2.086× [1.785, 2.261] inconclusive |
| super | 845.3914 | 863.8754 | 413.6886 | 0.979× [0.888, 1.084] | 2.044× [1.765, 2.328] faster | 2.088× [1.809, 2.417] faster |
| events | 594.4938 | 623.7680 | 613.5017 | 0.953× [0.877, 1.005] | 0.969× [0.941, 1.030] inconclusive | 1.017× [0.991, 1.102] inconclusive |

### Time construction and scope entry

| Sample | Old A | Old B | New C | A/B | A/C | B/C |
| --- | ---: | ---: | ---: | --- | --- | --- |
| medium | 2.4440 | 2.3744 | 1.0225 | 1.029× [0.920, 1.080] | 2.390× [1.925, 2.513] faster | 2.322× [2.030, 2.413] faster |
| large | 22.2834 | 26.0331 | 8.7269 | 0.856× [0.733, 0.968] | 2.553× [2.048, 2.779] inconclusive | 2.983× [2.367, 3.593] inconclusive |
| super | 275.5757 | 276.0417 | 108.3309 | 0.998× [0.867, 1.216] | 2.544× [1.927, 3.322] faster | 2.548× [1.870, 3.284] faster |
| events | 3.0152 | 2.9431 | 2.5623 | 1.024× [0.856, 1.163] | 1.177× [0.996, 1.357] inconclusive | 1.149× [0.930, 1.444] inconclusive |

### First access to Time.tdb

| Sample | Old A | Old B | New C | A/B | A/C | B/C |
| --- | ---: | ---: | ---: | --- | --- | --- |
| medium | 9.3646 | 8.9585 | 5.9174 | 1.045× [0.885, 1.211] | 1.583× [1.341, 1.757] faster | 1.514× [1.325, 1.630] faster |
| large | 45.4202 | 48.0458 | 24.8460 | 0.945× [0.854, 1.027] | 1.828× [1.702, 1.982] inconclusive | 1.934× [1.775, 2.130] inconclusive |
| super | 418.6954 | 401.5509 | 208.2058 | 1.043× [0.891, 1.120] | 2.011× [1.594, 2.251] faster | 1.929× [1.587, 2.449] faster |
| events | 590.2686 | 619.7431 | 610.4521 | 0.952× [0.878, 1.006] | 0.967× [0.942, 1.028] inconclusive | 1.015× [0.992, 1.102] inconclusive |

### MJD output

| Sample | Old A | Old B | New C | A/B | A/C | B/C |
| --- | ---: | ---: | ---: | --- | --- | --- |
| medium | 0.2747 | 0.2638 | 0.6045 | 1.041× [0.896, 1.369] | 0.454× [0.409, 0.564] slower | 0.436× [0.338, 0.515] slower |
| large | 4.0630 | 4.2211 | 4.6214 | 0.963× [0.812, 1.085] | 0.879× [0.812, 0.980] slower | 0.913× [0.801, 1.057] inconclusive |
| super | 116.0251 | 112.5509 | 63.3105 | 1.031× [0.795, 1.097] | 1.833× [1.693, 2.130] faster | 1.778× [1.678, 2.277] faster |
| events | 0.1642 | 0.1374 | 0.3356 | 1.195× [0.952, 1.828] | 0.489× [0.388, 0.752] inconclusive | 0.409× [0.352, 0.529] inconclusive |

