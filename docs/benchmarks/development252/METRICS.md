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
| medium | 2038.1955 | 2020.6322 | 22.9586 | 25.2921 | 19.9117 |
| large | 15453.7762 | 15576.0581 | 140.0334 | 151.4221 | 120.8827 |
| super | 106458.1455 | 105480.2522 | 958.0371 | 1002.7057 | 812.7985 |
| events | 725.3033 | 700.5256 | 624.3332 | 653.7623 | 657.3532 |

| Sample | Stock A/B | Stable |
| --- | --- | --- |
| medium | 1.009× [0.966, 1.073] | no |
| large | 0.992× [0.899, 1.024] | no |
| super | 1.009× [0.960, 1.022] | yes |
| events | 1.035× [0.828, 1.152] | no |

| Sample | Pair | Ratio and 95% interval |
| --- | --- | --- |
| medium | A/C | 88.777× [83.425, 96.411] faster |
| medium | A/D | 80.586× [72.542, 87.804] faster |
| medium | C/D | 0.908× [0.821, 1.005] inconclusive |
| medium | A/E | 102.362× [67.320, 118.839] faster |
| medium | E/C | 0.867× [0.763, 1.295] inconclusive |
| medium | E/D | 0.787× [0.688, 1.183] inconclusive |
| large | A/C | 110.358× [85.912, 126.729] faster |
| large | A/D | 102.058× [80.107, 123.532] faster |
| large | C/D | 0.925× [0.711, 1.300] inconclusive |
| large | A/E | 127.841× [95.232, 160.334] faster |
| large | E/C | 0.863× [0.664, 1.036] inconclusive |
| large | E/D | 0.798× [0.557, 1.159] inconclusive |
| super | A/C | 111.121× [88.232, 128.544] faster |
| super | A/D | 106.171× [83.671, 117.973] faster |
| super | C/D | 0.955× [0.768, 1.141] inconclusive |
| super | A/E | 130.977× [104.230, 148.435] faster |
| super | E/C | 0.848× [0.696, 1.065] inconclusive |
| super | E/D | 0.811× [0.691, 1.010] inconclusive |
| events | A/C | 1.162× [0.981, 1.203] inconclusive |
| events | A/D | 1.109× [0.984, 1.169] inconclusive |
| events | C/D | 0.955× [0.908, 1.099] inconclusive |
| events | A/E | 1.103× [0.978, 1.129] inconclusive |
| events | E/C | 1.053× [0.907, 1.138] inconclusive |
| events | E/D | 1.005× [0.938, 1.093] inconclusive |

## In-memory column through TDB MJD

Median milliseconds across ten rounds.

| Sample | A | B | C | D | E |
| --- | ---: | ---: | ---: | ---: | ---: |
| medium | 2032.4262 | 2014.8391 | 17.4901 | 18.5513 | 13.6088 |
| large | 15447.4797 | 15570.5913 | 133.7876 | 145.7540 | 112.9469 |
| super | 106334.5648 | 105426.7579 | 912.7126 | 864.6832 | 666.2898 |
| events | 702.1889 | 683.2570 | 610.6082 | 631.4095 | 639.7813 |

| Sample | Stock A/B | Stable |
| --- | --- | --- |
| medium | 1.009× [0.967, 1.072] | no |
| large | 0.992× [0.899, 1.024] | no |
| super | 1.009× [0.960, 1.022] | yes |
| events | 1.028× [0.827, 1.142] | no |

| Sample | Pair | Ratio and 95% interval |
| --- | --- | --- |
| medium | A/C | 116.204× [108.992, 129.830] faster |
| medium | A/D | 109.557× [97.916, 116.562] faster |
| medium | C/D | 0.943× [0.820, 1.018] inconclusive |
| medium | A/E | 149.346× [98.494, 168.176] faster |
| medium | E/C | 0.778× [0.703, 1.168] inconclusive |
| medium | E/D | 0.734× [0.675, 1.103] inconclusive |
| large | A/C | 115.463× [91.111, 133.639] faster |
| large | A/D | 105.983× [83.731, 132.112] faster |
| large | C/D | 0.918× [0.697, 1.354] inconclusive |
| large | A/E | 136.768× [99.093, 170.710] faster |
| large | E/C | 0.844× [0.665, 1.063] inconclusive |
| large | E/D | 0.775× [0.529, 1.204] inconclusive |
| super | A/C | 116.504× [97.836, 135.979] faster |
| super | A/D | 122.975× [95.104, 136.031] faster |
| super | C/D | 1.056× [0.806, 1.176] inconclusive |
| super | A/E | 159.592× [122.694, 165.212] faster |
| super | E/C | 0.730× [0.671, 0.975] slower |
| super | E/D | 0.771× [0.659, 0.976] slower |
| events | A/C | 1.150× [0.982, 1.201] inconclusive |
| events | A/D | 1.112× [0.990, 1.177] inconclusive |
| events | C/D | 0.967× [0.919, 1.100] inconclusive |
| events | A/E | 1.098× [0.980, 1.124] inconclusive |
| events | E/C | 1.048× [0.913, 1.139] inconclusive |
| events | E/D | 1.013× [0.940, 1.099] inconclusive |

## First access to Time.tdb

Median milliseconds across ten rounds.

| Sample | A | B | C | D |
| --- | ---: | ---: | ---: | ---: |
| medium | 2015.3719 | 1987.6861 | 11.0074 | 11.5586 |
| large | 15195.7220 | 15355.6883 | 62.4579 | 72.2113 |
| super | 102168.7037 | 101494.4161 | 432.9240 | 409.8454 |
| events | 698.5025 | 680.3960 | 608.0245 | 628.4971 |

| Sample | Stock A/B | Stable |
| --- | --- | --- |
| medium | 1.014× [0.968, 1.074] | no |
| large | 0.990× [0.898, 1.009] | no |
| super | 1.007× [0.956, 1.026] | yes |
| events | 1.027× [0.826, 1.143] | no |

| Sample | Pair | Ratio and 95% interval |
| --- | --- | --- |
| medium | A/C | 183.093× [171.896, 197.582] faster |
| medium | A/D | 174.362× [148.748, 186.277] faster |
| medium | C/D | 0.952× [0.788, 1.036] inconclusive |
| large | A/C | 243.295× [153.645, 275.805] faster |
| large | A/D | 210.434× [118.964, 266.973] faster |
| large | C/D | 0.865× [0.471, 1.553] inconclusive |
| super | A/C | 235.997× [208.098, 282.180] **passes 100×** |
| super | A/D | 249.286× [207.001, 273.928] **passes 100×** |
| super | C/D | 1.056× [0.843, 1.222] inconclusive |
| events | A/C | 1.149× [0.984, 1.199] inconclusive |
| events | A/D | 1.111× [0.991, 1.177] inconclusive |
| events | C/D | 0.967× [0.920, 1.099] inconclusive |

## Time construction and scope entry

Median milliseconds across ten rounds.

| Sample | A | B | C | D |
| --- | ---: | ---: | ---: | ---: |
| medium | 17.3608 | 17.0160 | 5.1023 | 5.6786 |
| large | 249.8365 | 219.1287 | 54.3875 | 41.3020 |
| super | 3390.1368 | 3494.0589 | 213.5722 | 279.0613 |
| events | 2.6394 | 2.5051 | 2.6833 | 2.7223 |

| Sample | Stock A/B | Stable |
| --- | --- | --- |
| medium | 1.020× [0.699, 1.164] | no |
| large | 1.140× [0.757, 1.434] | no |
| super | 0.970× [0.807, 1.194] | no |
| events | 1.054× [0.882, 1.630] | no |

| Sample | Pair | Ratio and 95% interval |
| --- | --- | --- |
| medium | A/C | 3.403× [3.010, 4.041] faster |
| medium | A/D | 3.057× [2.666, 3.466] faster |
| medium | C/D | 0.899× [0.797, 0.959] slower |
| large | A/C | 4.594× [3.282, 6.725] inconclusive |
| large | A/D | 6.049× [4.107, 8.343] inconclusive |
| large | C/D | 1.317× [0.900, 1.809] inconclusive |
| super | A/C | 15.873× [9.689, 19.931] faster |
| super | A/D | 12.148× [8.071, 16.222] faster |
| super | C/D | 0.765× [0.606, 1.110] inconclusive |
| events | A/C | 0.984× [0.840, 1.530] inconclusive |
| events | A/D | 0.970× [0.618, 1.408] inconclusive |
| events | C/D | 0.986× [0.548, 1.183] inconclusive |

## Opening and reading data

Median milliseconds across ten rounds.

| Sample | A | B | C | D | E |
| --- | ---: | ---: | ---: | ---: | ---: |
| medium | 5.5624 | 6.4079 | 5.6323 | 6.3314 | 5.8089 |
| large | 6.4223 | 5.8002 | 6.0016 | 6.4294 | 5.8388 |
| super | 97.0116 | 66.6332 | 85.7084 | 113.9725 | 138.4946 |
| events | 17.3220 | 15.1620 | 15.2064 | 17.2095 | 15.9150 |

| Sample | Stock A/B | Stable |
| --- | --- | --- |
| medium | 0.868× [0.780, 1.152] | no |
| large | 1.107× [0.905, 1.643] | no |
| super | 1.456× [0.676, 2.336] | no |
| events | 1.142× [0.878, 1.351] | no |

| Sample | Pair | Ratio and 95% interval |
| --- | --- | --- |
| medium | A/C | 0.988× [0.929, 1.391] inconclusive |
| medium | A/D | 0.879× [0.749, 1.326] inconclusive |
| medium | C/D | 0.890× [0.760, 1.004] inconclusive |
| medium | A/E | 0.958× [0.688, 1.404] inconclusive |
| medium | E/C | 1.031× [0.939, 1.682] inconclusive |
| medium | E/D | 0.917× [0.761, 1.451] inconclusive |
| large | A/C | 1.070× [0.766, 1.510] inconclusive |
| large | A/D | 0.999× [0.820, 1.447] inconclusive |
| large | C/D | 0.933× [0.785, 1.375] inconclusive |
| large | A/E | 1.100× [0.906, 1.494] inconclusive |
| large | E/C | 0.973× [0.733, 1.367] inconclusive |
| large | E/D | 0.908× [0.724, 1.346] inconclusive |
| super | A/C | 1.132× [0.572, 2.499] inconclusive |
| super | A/D | 0.851× [0.420, 1.483] inconclusive |
| super | C/D | 0.752× [0.416, 1.316] inconclusive |
| super | A/E | 0.700× [0.450, 1.390] inconclusive |
| super | E/C | 1.616× [0.612, 3.079] inconclusive |
| super | E/D | 1.215× [0.596, 1.775] inconclusive |
| events | A/C | 1.139× [0.939, 1.460] inconclusive |
| events | A/D | 1.007× [0.721, 1.315] inconclusive |
| events | C/D | 0.884× [0.663, 1.094] inconclusive |
| events | A/E | 1.088× [0.873, 1.233] inconclusive |
| events | E/C | 1.047× [0.909, 1.287] inconclusive |
| events | E/D | 0.925× [0.720, 1.338] inconclusive |

## Process resources

Median total CPU time in milliseconds. Peak RSS is the cumulative high
water mark of the measuring process in MiB, including validation and earlier runs.
These figures cannot isolate memory usage by implementation.

| Sample | A | B | C | D | E | Peak MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| medium | 2024.9985 | 2020.2609 | 22.9217 | 25.3048 | 19.9254 | 155.11 |
| large | 15380.2904 | 15562.6954 | 140.0130 | 151.4141 | 120.7662 | 233.04 |
| super | 106336.7523 | 105309.7314 | 957.6350 | 977.0691 | 811.6561 | 742.80 |
| events | 724.8891 | 700.3994 | 623.9211 | 653.4018 | 657.2060 | 742.80 |
