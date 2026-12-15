# Fermi LAT table copies

Each row compares identical representations. Original events have 23 columns.
The other rows copy a prepared 128-bin histogram and one identifier per event
in its metadata. Their timings exclude product construction and file reads.

Values are stock time divided by test time with paired 95% bootstrap intervals.
Repeat compares two stock calls. An unstable repeat overrides every speed verdict.
Scope includes activation and restoration. Local uses the Rastropy Table class.
On original events and NumPy arrays the local copy delegated to Astropy.

## 100,000 events

| Copy | Repeat | Scope | Local |
|---|---|---|---|
| Original events | 0.966× [0.576, 1.199] Inconclusive | 0.990× [0.726, 1.133] Inconclusive | 0.946× [0.791, 1.082] Inconclusive |
| List | 0.845× [0.679, 1.063] Inconclusive | 16.376× [14.073, 17.707] Inconclusive | 16.723× [15.406, 17.734] Inconclusive |
| Tuple | 0.977× [0.895, 1.119] Inconclusive | 30.585× [28.864, 33.769] Inconclusive | 30.793× [28.685, 34.632] Inconclusive |
| NumPy array | 0.964× [0.863, 1.114] Inconclusive | 0.813× [0.634, 0.947] Inconclusive | 0.759× [0.600, 0.988] Inconclusive |

Median elapsed / CPU milliseconds and peak process RSS including preparation.

| Copy | Stock | Repeat | Scope | Local | MiB |
|---|---:|---:|---:|---:|---:|
| Original events | 32.5703 / 31.9553 | 33.7067 / 31.6133 | 32.9135 / 32.9248 | 34.4124 / 34.4339 | 673.8 |
| List | 38.7678 / 38.7796 | 45.8531 / 40.7691 | 2.3673 / 2.3797 | 2.3182 / 2.3220 | 83.3 |
| Tuple | 41.9493 / 41.9483 | 42.9548 / 42.9501 | 1.3715 / 1.3829 | 1.3623 / 1.3718 | 82.6 |
| NumPy array | 0.6968 / 0.7054 | 0.7229 / 0.7318 | 0.8566 / 0.8661 | 0.9184 / 0.9335 | 77.2 |

## 1,000,000 events

| Copy | Repeat | Scope | Local |
|---|---|---|---|
| Original events | 0.857× [0.752, 0.985] Inconclusive | 0.878× [0.767, 1.013] Inconclusive | 0.985× [0.885, 1.092] Inconclusive |
| List | 1.046× [0.939, 1.159] Inconclusive | 20.143× [17.900, 22.088] Inconclusive | 18.049× [11.765, 22.707] Inconclusive |
| Tuple | 0.961× [0.900, 1.059] Inconclusive | 58.173× [51.936, 62.488] Inconclusive | 51.577× [41.941, 60.082] Inconclusive |
| NumPy array | 0.989× [0.917, 1.119] Inconclusive | 0.890× [0.709, 1.040] Inconclusive | 0.969× [0.794, 1.089] Inconclusive |

Median elapsed / CPU milliseconds and peak process RSS including preparation.

| Copy | Stock | Repeat | Scope | Local | MiB |
|---|---:|---:|---:|---:|---:|
| Original events | 275.9209 / 275.8363 | 321.8073 / 321.6579 | 314.3523 / 313.3421 | 280.0711 / 268.1638 | 806.0 |
| List | 435.2142 / 435.0875 | 416.1016 / 411.6887 | 21.6060 / 21.6060 | 24.1123 / 24.1258 | 238.6 |
| Tuple | 450.4692 / 450.2704 | 468.9025 / 468.6238 | 7.7437 / 7.7417 | 8.7340 / 8.7463 | 245.2 |
| NumPy array | 1.5855 / 1.6256 | 1.6024 / 1.5714 | 1.7812 / 1.7967 | 1.6364 / 1.6484 | 192.6 |

## 3,776,789 events

| Copy | Repeat | Scope | Local |
|---|---|---|---|
| Original events | 1.054× [0.851, 1.180] Inconclusive | 0.829× [0.773, 0.890] Inconclusive | 0.855× [0.749, 1.022] Inconclusive |
| List | 1.190× [0.993, 1.307] Inconclusive | 24.529× [20.854, 32.338] Inconclusive | 26.215× [20.876, 31.593] Inconclusive |
| Tuple | 0.912× [0.865, 1.008] Inconclusive | 82.994× [79.657, 90.820] Inconclusive | 77.811× [65.634, 88.221] Inconclusive |
| NumPy array | 1.009× [0.788, 1.196] Inconclusive | 0.897× [0.666, 1.114] Inconclusive | 0.951× [0.890, 1.115] Inconclusive |

Median elapsed / CPU milliseconds and peak process RSS including preparation.

| Copy | Stock | Repeat | Scope | Local | MiB |
|---|---:|---:|---:|---:|---:|
| Original events | 1479.9296 / 1470.6653 | 1403.8512 / 1399.7110 | 1784.2118 / 1775.5231 | 1731.7017 / 1720.0364 | 1213.8 |
| List | 1969.4256 / 1924.8396 | 1654.7707 / 1647.2811 | 80.2883 / 80.2050 | 75.1260 / 67.2947 | 733.7 |
| Tuple | 1620.4568 / 1617.5935 | 1776.3189 / 1714.5509 | 19.5251 / 19.5377 | 20.8255 / 20.8390 | 758.9 |
| NumPy array | 3.9788 / 3.9734 | 3.9428 / 3.9641 | 4.4351 / 4.4488 | 4.1849 / 4.1439 | 560.3 |

## Conditions

AMD EPYC Processor (with IBPB), logical CPU 1, Python 3.12.16,
Astropy 7.2.4 and NumPy 2.5.5. Single numerical thread. The
[method](METHOD.md) specifies one warmup per arm, 12 paired rounds and
10,000 whole-round resamples. All 624 copies passed the recorded checks.
The 12 cases share one source and have no additional project weight.

Measured revision `a8cd8b5f7e4a730f27946c15e3a814c90cec2878`. Native library SHA-256
`b035cd7ba617423d162cac0461f44b3132861df9c0cfeee428847e3e39159b76`.
