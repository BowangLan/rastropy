# Timing tables

A and B use stock Astropy. C changes the import to Rastropy. D puts original
Astropy calls in the time scope. E manually deduplicates scalar input with
NumPy and expands observer positions and dates. Each pair divides the first
median by the second. Intervals use 20,000 paired bootstrap draws.
See the [design](design.md) for the precise timing boundaries and decision rules.
Ratios and decisions use unrounded values. A/B is the repeatability check.
The 100× screen applies to A/C and A/D only. The samples overlap.

## File open through barycentric arrival MJD

Median milliseconds across ten rounds.

| Sample | A | B | C | D | E |
| --- | ---: | ---: | ---: | ---: | ---: |
| medium | 7383.1265 | 7513.0545 | 57.3674 | 54.2621 | 53.5697 |
| large | 45657.8725 | 44772.3153 | 171.3310 | 170.9530 | 209.0892 |
| super | 252145.3381 | 248873.1415 | 723.9336 | 456.9203 | 690.8945 |
| events | 1688.0710 | 1672.9133 | 1745.3793 | 1711.6221 | 1736.3609 |

| Sample | Stock A/B | Stable |
| --- | --- | --- |
| medium | 0.983× [0.944, 1.015] | no |
| large | 1.020× [0.975, 1.090] | no |
| super | 1.013× [0.983, 1.054] | no |
| events | 1.009× [0.955, 1.045] | yes |

| Sample | Pair | Ratio and 95% interval |
| --- | --- | --- |
| medium | A/C | 128.699× [95.199, 158.957] faster |
| medium | A/D | 136.064× [91.106, 157.847] faster |
| medium | C/D | 1.057× [0.791, 1.429] inconclusive |
| medium | A/E | 137.823× [63.820, 148.891] faster |
| medium | E/C | 0.934× [0.705, 1.943] inconclusive |
| medium | E/D | 0.987× [0.651, 2.224] inconclusive |
| large | A/C | 266.489× [207.719, 347.369] faster |
| large | A/D | 267.078× [218.317, 317.011] faster |
| large | C/D | 1.002× [0.693, 1.335] inconclusive |
| large | A/E | 218.365× [196.269, 322.600] faster |
| large | E/C | 1.220× [0.688, 1.670] inconclusive |
| large | E/D | 1.223× [0.756, 1.500] inconclusive |
| super | A/C | 348.299× [315.794, 402.239] faster |
| super | A/D | 551.837× [463.262, 691.729] faster |
| super | C/D | 1.584× [1.231, 2.107] faster |
| super | A/E | 364.955× [330.537, 409.718] faster |
| super | E/C | 0.954× [0.820, 1.158] inconclusive |
| super | E/D | 1.512× [1.213, 1.932] faster |
| events | A/C | 0.967× [0.917, 1.019] inconclusive |
| events | A/D | 0.986× [0.934, 1.057] inconclusive |
| events | C/D | 1.020× [0.968, 1.103] inconclusive |
| events | A/E | 0.972× [0.913, 1.030] inconclusive |
| events | E/C | 0.995× [0.927, 1.072] inconclusive |
| events | E/D | 1.014× [0.968, 1.091] inconclusive |

## In-memory columns through barycentric arrival MJD

Median milliseconds across ten rounds.

| Sample | A | B | C | D | E |
| --- | ---: | ---: | ---: | ---: | ---: |
| medium | 7367.0830 | 7490.9106 | 35.2126 | 32.6625 | 34.2248 |
| large | 45609.3777 | 44756.6120 | 124.1352 | 120.2568 | 129.7419 |
| super | 251979.3213 | 248763.0369 | 622.4387 | 349.6717 | 550.7325 |
| events | 1671.8138 | 1659.5141 | 1728.6939 | 1693.3278 | 1721.5669 |

| Sample | Stock A/B | Stable |
| --- | --- | --- |
| medium | 0.983× [0.943, 1.017] | no |
| large | 1.019× [0.975, 1.090] | no |
| super | 1.013× [0.983, 1.054] | no |
| events | 1.007× [0.955, 1.044] | yes |

| Sample | Pair | Ratio and 95% interval |
| --- | --- | --- |
| medium | A/C | 209.217× [139.886, 233.686] faster |
| medium | A/D | 225.551× [195.283, 237.600] faster |
| medium | C/D | 1.078× [1.008, 1.478] faster |
| medium | A/E | 215.255× [184.962, 230.589] faster |
| medium | E/C | 0.972× [0.699, 1.166] inconclusive |
| medium | E/D | 1.048× [0.905, 1.228] inconclusive |
| large | A/C | 367.417× [305.779, 400.538] faster |
| large | A/D | 379.266× [323.217, 429.837] faster |
| large | C/D | 1.032× [0.901, 1.181] inconclusive |
| large | A/E | 351.539× [304.164, 364.700] faster |
| large | E/C | 1.045× [0.875, 1.227] inconclusive |
| large | E/D | 1.079× [0.914, 1.286] inconclusive |
| super | A/C | 404.826× [377.896, 446.530] faster |
| super | A/D | 720.617× [677.428, 774.701] faster |
| super | C/D | 1.780× [1.621, 1.954] faster |
| super | A/E | 457.535× [417.744, 493.181] faster |
| super | E/C | 0.885× [0.802, 0.986] slower |
| super | E/D | 1.575× [1.483, 1.781] faster |
| events | A/C | 0.967× [0.916, 1.021] inconclusive |
| events | A/D | 0.987× [0.935, 1.057] inconclusive |
| events | C/D | 1.021× [0.969, 1.103] inconclusive |
| events | A/E | 0.971× [0.913, 1.029] inconclusive |
| events | E/C | 0.996× [0.927, 1.071] inconclusive |
| events | E/D | 1.017× [0.966, 1.091] inconclusive |

## Light travel time

Median milliseconds across ten rounds.

| Sample | A | B | C | D |
| --- | ---: | ---: | ---: | ---: |
| medium | 7363.0868 | 7485.6241 | 32.1017 | 30.0934 |
| large | 45580.9664 | 44731.8884 | 111.8144 | 106.3318 |
| super | 251796.0088 | 248569.1063 | 546.7837 | 302.8599 |
| events | 1668.2805 | 1656.7803 | 1725.9378 | 1689.8686 |

| Sample | Stock A/B | Stable |
| --- | --- | --- |
| medium | 0.984× [0.943, 1.017] | no |
| large | 1.019× [0.975, 1.090] | no |
| super | 1.013× [0.984, 1.054] | no |
| events | 1.007× [0.955, 1.044] | yes |

| Sample | Pair | Ratio and 95% interval |
| --- | --- | --- |
| medium | A/C | 229.367× [160.081, 255.897] faster |
| medium | A/D | 244.674× [222.599, 258.682] faster |
| medium | C/D | 1.067× [0.993, 1.465] inconclusive |
| large | A/C | 407.648× [339.742, 445.771] faster |
| large | A/D | 428.667× [355.332, 468.922] faster |
| large | C/D | 1.052× [0.942, 1.189] inconclusive |
| super | A/C | 460.504× [428.806, 517.110] faster |
| super | A/D | 831.394× [773.190, 894.908] faster |
| super | C/D | 1.805× [1.617, 1.966] faster |
| events | A/C | 0.967× [0.916, 1.022] inconclusive |
| events | A/D | 0.987× [0.935, 1.057] inconclusive |
| events | C/D | 1.021× [0.970, 1.102] inconclusive |

## Position, site, time and scope entry

Median milliseconds across ten rounds.

| Sample | A | B | C | D |
| --- | ---: | ---: | ---: | ---: |
| medium | 2.5393 | 2.5385 | 1.6130 | 1.7851 |
| large | 12.5626 | 12.5001 | 4.6373 | 5.2015 |
| super | 101.8602 | 97.5690 | 24.2863 | 25.9327 |
| events | 2.0462 | 1.8984 | 2.0537 | 1.9863 |

| Sample | Stock A/B | Stable |
| --- | --- | --- |
| medium | 1.000× [0.961, 1.078] | no |
| large | 1.005× [0.877, 1.091] | no |
| super | 1.044× [0.821, 1.236] | no |
| events | 1.078× [0.801, 1.558] | no |

| Sample | Pair | Ratio and 95% interval |
| --- | --- | --- |
| medium | A/C | 1.574× [1.104, 1.704] faster |
| medium | A/D | 1.423× [0.843, 1.526] inconclusive |
| medium | C/D | 0.904× [0.643, 1.231] inconclusive |
| large | A/C | 2.709× [1.378, 3.257] faster |
| large | A/D | 2.415× [1.350, 2.767] faster |
| large | C/D | 0.892× [0.494, 1.683] inconclusive |
| super | A/C | 4.194× [3.235, 4.878] faster |
| super | A/D | 3.928× [3.516, 4.891] faster |
| super | C/D | 0.937× [0.824, 1.261] inconclusive |
| events | A/C | 0.996× [0.802, 1.217] inconclusive |
| events | A/D | 1.030× [0.888, 1.625] inconclusive |
| events | C/D | 1.034× [0.906, 1.415] inconclusive |

## Opening and reading data

Median milliseconds across ten rounds.

| Sample | A | B | C | D | E |
| --- | ---: | ---: | ---: | ---: | ---: |
| medium | 16.5686 | 16.0055 | 15.5007 | 19.2214 | 17.8235 |
| large | 17.2055 | 17.8936 | 18.9579 | 48.7150 | 67.9043 |
| super | 41.2144 | 41.1402 | 61.6686 | 100.9062 | 156.3948 |
| events | 15.0360 | 13.9494 | 14.3559 | 15.3748 | 16.7406 |

| Sample | Stock A/B | Stable |
| --- | --- | --- |
| medium | 1.035× [0.909, 1.438] | no |
| large | 0.962× [0.391, 3.893] | no |
| super | 1.002× [0.402, 4.146] | no |
| events | 1.078× [0.945, 1.198] | no |

| Sample | Pair | Ratio and 95% interval |
| --- | --- | --- |
| medium | A/C | 1.069× [0.723, 1.182] inconclusive |
| medium | A/D | 0.862× [0.369, 1.118] inconclusive |
| medium | C/D | 0.806× [0.430, 1.314] inconclusive |
| medium | A/E | 0.930× [0.211, 1.137] inconclusive |
| medium | E/C | 1.150× [0.706, 5.200] inconclusive |
| medium | E/D | 0.927× [0.387, 4.398] inconclusive |
| large | A/C | 0.908× [0.183, 3.446] inconclusive |
| large | A/D | 0.353× [0.182, 3.777] inconclusive |
| large | C/D | 0.389× [0.201, 5.141] inconclusive |
| large | A/E | 0.253× [0.187, 2.746] inconclusive |
| large | E/C | 3.582× [0.191, 4.943] inconclusive |
| large | E/D | 1.394× [0.199, 5.102] inconclusive |
| super | A/C | 0.668× [0.230, 3.351] inconclusive |
| super | A/D | 0.408× [0.209, 3.672] inconclusive |
| super | C/D | 0.611× [0.237, 4.138] inconclusive |
| super | A/E | 0.264× [0.177, 2.887] inconclusive |
| super | E/C | 2.536× [0.240, 4.241] inconclusive |
| super | E/D | 1.550× [0.246, 4.484] inconclusive |
| events | A/C | 1.047× [0.768, 1.179] inconclusive |
| events | A/D | 0.978× [0.736, 1.113] inconclusive |
| events | C/D | 0.934× [0.694, 1.290] inconclusive |
| events | A/E | 0.898× [0.770, 1.068] inconclusive |
| events | E/C | 1.166× [0.847, 1.363] inconclusive |
| events | E/D | 1.089× [0.788, 1.389] inconclusive |

## Addition, MJD and scope exit

Median milliseconds across ten rounds.

| Sample | A | B | C | D |
| --- | ---: | ---: | ---: | ---: |
| medium | 1.2919 | 1.1097 | 1.2190 | 0.9501 |
| large | 13.1344 | 15.0059 | 6.1474 | 4.3637 |
| super | 86.7550 | 85.6843 | 48.0215 | 20.8972 |
| events | 0.3857 | 0.4308 | 0.6003 | 0.4160 |

| Sample | Stock A/B | Stable |
| --- | --- | --- |
| medium | 1.164× [0.652, 1.785] | no |
| large | 0.875× [0.816, 1.127] | no |
| super | 1.012× [0.863, 1.168] | no |
| events | 0.896× [0.668, 0.999] | no |

| Sample | Pair | Ratio and 95% interval |
| --- | --- | --- |
| medium | A/C | 1.060× [0.734, 1.502] inconclusive |
| medium | A/D | 1.360× [0.727, 1.999] inconclusive |
| medium | C/D | 1.283× [0.734, 1.505] inconclusive |
| large | A/C | 2.137× [1.974, 2.510] inconclusive |
| large | A/D | 3.010× [2.791, 3.376] inconclusive |
| large | C/D | 1.409× [1.282, 1.517] inconclusive |
| super | A/C | 1.807× [1.627, 2.076] faster |
| super | A/D | 4.152× [3.556, 4.786] faster |
| super | C/D | 2.298× [2.103, 2.643] faster |
| events | A/C | 0.643× [0.535, 0.758] inconclusive |
| events | A/D | 0.927× [0.782, 1.044] inconclusive |
| events | C/D | 1.443× [1.224, 1.738] inconclusive |

## Follow-up apparent sidereal time

Median milliseconds across ten rounds.

| Sample | A | B | C | D | E |
| --- | ---: | ---: | ---: | ---: | ---: |
| medium | 2345.7098 | 2353.9772 | 5.5098 | 5.4079 | 4.7145 |
| large | 14344.3242 | 14519.0145 | 20.6083 | 22.7681 | 18.1736 |
| super | 77323.4538 | 77338.8194 | 54.5294 | 54.5498 | 35.0491 |
| events | 520.3410 | 498.6827 | 557.9844 | 517.3886 | 496.9583 |

| Sample | Stock A/B | Stable |
| --- | --- | --- |
| medium | 0.996× [0.939, 1.053] | no |
| large | 0.988× [0.966, 1.036] | yes |
| super | 1.000× [0.968, 1.022] | yes |
| events | 1.043× [0.981, 1.085] | no |

| Sample | Pair | Ratio and 95% interval |
| --- | --- | --- |
| medium | A/C | 425.731× [353.850, 464.674] faster |
| medium | A/D | 433.760× [415.605, 471.459] faster |
| medium | C/D | 1.019× [0.956, 1.233] inconclusive |
| medium | A/E | 497.552× [447.176, 531.224] faster |
| medium | E/C | 0.856× [0.711, 0.974] slower |
| medium | E/D | 0.872× [0.834, 0.995] slower |
| large | A/C | 696.045× [659.564, 730.705] **passes 100×** |
| large | A/D | 630.018× [595.670, 666.705] **passes 100×** |
| large | C/D | 0.905× [0.855, 0.960] slower |
| large | A/E | 789.297× [763.112, 831.448] faster |
| large | E/C | 0.882× [0.811, 0.954] slower |
| large | E/D | 0.798× [0.749, 0.845] slower |
| super | A/C | 1418.014× [1209.956, 1518.858] **passes 100×** |
| super | A/D | 1417.483× [1340.375, 1516.156] **passes 100×** |
| super | C/D | 1.000× [0.933, 1.153] inconclusive |
| super | A/E | 2206.144× [2041.965, 2365.727] faster |
| super | E/C | 0.643× [0.566, 0.699] slower |
| super | E/D | 0.643× [0.606, 0.700] slower |
| events | A/C | 0.933× [0.855, 1.056] inconclusive |
| events | A/D | 1.006× [0.952, 1.069] inconclusive |
| events | C/D | 1.078× [0.963, 1.169] inconclusive |
| events | A/E | 1.047× [0.973, 1.071] inconclusive |
| events | E/C | 0.891× [0.850, 1.016] inconclusive |
| events | E/D | 0.961× [0.927, 1.034] inconclusive |

## Process resources

Median total CPU time in milliseconds. Peak RSS is the cumulative high
water mark of the measuring process in MiB, including validation and earlier runs.
These figures cannot isolate memory usage by implementation.

| Sample | A | B | C | D | E | Peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| medium | 7378.3366 | 7510.7019 | 57.3582 | 54.2429 | 53.5831 | 268.47 |
| large | 45587.3348 | 44748.8418 | 171.0495 | 170.7723 | 206.7497 | 636.16 |
| super | 251850.9676 | 248680.9419 | 723.0046 | 456.8140 | 690.5034 | 2500.12 |
| events | 1687.7185 | 1672.6984 | 1744.9973 | 1711.2080 | 1735.7098 | 2500.12 |
