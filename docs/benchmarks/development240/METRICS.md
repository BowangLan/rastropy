# Fermi LAT week 448 · elapsed time

See the [interactive comparison](timings.html), [measurement design](design.md),
[raw journal](raw/measure.jsonl) and [recalculated results](AUDIT.json).
Each median uses twelve turns. Each paired interval resamples the same
twelve rounds across all four roles 10,000 times. The trials share
a machine, processes and file pages. These descriptive 95% intervals
omit between-host and between-dataset uncertainty.

## Current build against Astropy

These are wall medians in milliseconds from the current process.
The ratio is stock time divided by accelerated time. The control
compares stock in the previous process with stock in this one.
The final column applies the exploratory test in the design.

| Case | Photons | Astropy ms | Current ms | Ratio (95%) | Control (95%) | Direction |
|---|---:|---:|---:|---:|---:|---|
| File to selection | 100,000 | 89.732 | 60.914 | 1.473× (1.300–1.664) | 1.054× (0.911–1.312) | inconclusive |
| File to selection | 1,000,000 | 727.546 | 318.641 | 2.283× (2.116–2.671) | 1.005× (0.839–1.113) | faster |
| File to selection | 3,776,789 | 3135.015 | 1420.284 | 2.207× (1.993–2.661) | 0.982× (0.844–1.183) | faster |
| FITS-order offsets | 100,000 | 24.582 | 6.061 | 4.056× (3.701–4.518) | 1.127× (1.005–1.188) | inconclusive |
| FITS-order offsets | 1,000,000 | 449.833 | 56.562 | 7.953× (7.010–8.528) | 0.986× (0.896–1.091) | faster |
| FITS-order offsets | 3,776,789 | 2127.100 | 322.000 | 6.606× (5.607–7.192) | 0.924× (0.848–1.104) | inconclusive |
| Native-order offsets | 100,000 | 25.854 | 6.171 | 4.190× (3.758–5.459) | 1.090× (0.965–1.342) | inconclusive |
| Native-order offsets | 1,000,000 | 506.389 | 61.171 | 8.278× (6.618–9.479) | 0.927× (0.801–1.076) | inconclusive |
| Native-order offsets | 3,776,789 | 1989.157 | 308.509 | 6.448× (5.445–6.963) | 0.939× (0.874–1.059) | inconclusive |

## Effect of changing wheels

Previous and current use the same public scopes. Stock in this table
is the previous wheel process’s own control. The change ratio compares
the two accelerated roles directly. Values above one favor the new wheel.

| Case | Photons | Stock ms | Previous ms | Stock / previous (95%) | Previous / current (95%) | Direction |
|---|---:|---:|---:|---:|---:|---|
| File to selection | 100,000 | 94.621 | 86.503 | 1.094× (0.878–1.411) | 1.420× (1.214–1.915) | inconclusive |
| File to selection | 1,000,000 | 731.530 | 473.677 | 1.544× (1.349–1.744) | 1.487× (1.338–1.840) | faster |
| File to selection | 3,776,789 | 3077.635 | 2298.621 | 1.339× (1.276–1.627) | 1.618× (1.474–1.809) | faster |
| FITS-order offsets | 100,000 | 27.706 | 21.668 | 1.279× (1.148–1.440) | 3.575× (3.049–4.021) | inconclusive |
| FITS-order offsets | 1,000,000 | 443.655 | 252.748 | 1.755× (1.439–1.956) | 4.469× (3.906–5.153) | faster |
| FITS-order offsets | 3,776,789 | 1966.087 | 1406.245 | 1.398× (1.282–1.561) | 4.367× (3.691–4.895) | inconclusive |
| Native-order offsets | 100,000 | 28.190 | 10.978 | 2.568× (2.319–3.321) | 1.779× (1.557–1.998) | inconclusive |
| Native-order offsets | 1,000,000 | 469.497 | 107.656 | 4.361× (3.422–5.642) | 1.760× (1.292–2.241) | inconclusive |
| Native-order offsets | 3,776,789 | 1868.539 | 519.145 | 3.599× (3.181–3.902) | 1.683× (1.494–1.895) | inconclusive |

## Process CPU time and memory

Median process CPU milliseconds for each role and maximum Linux
high-water marks through each case in MiB. Workers persist across
the cases in this table’s order. High-water marks include inputs,
warmups, verification of prior calls and both roles in that process.
They cannot establish a per-call memory saving.

| Case | Photons | Prior stock | Previous | New stock | Current | Prior MiB | New MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| FITS-order offsets | 100,000 | 27.703 | 21.678 | 24.591 | 6.074 | 201.703 | 202.105 |
| Native-order offsets | 100,000 | 28.200 | 11.002 | 25.850 | 6.187 | 201.770 | 202.105 |
| File to selection | 100,000 | 94.534 | 86.502 | 89.742 | 60.510 | 211.656 | 211.867 |
| FITS-order offsets | 1,000,000 | 431.174 | 252.535 | 449.729 | 56.576 | 326.715 | 326.930 |
| Native-order offsets | 1,000,000 | 469.457 | 100.401 | 500.420 | 61.182 | 326.715 | 326.930 |
| File to selection | 1,000,000 | 731.125 | 473.632 | 727.034 | 318.490 | 424.023 | 424.234 |
| FITS-order offsets | 3,776,789 | 1953.254 | 1405.339 | 2125.594 | 321.721 | 708.004 | 671.918 |
| Native-order offsets | 3,776,789 | 1867.689 | 518.739 | 1963.054 | 308.510 | 708.004 | 671.918 |
| File to selection | 3,776,789 | 3075.668 | 2281.126 | 3133.356 | 1391.664 | 1035.188 | 1034.652 |

0 of 9 cases passed the 100× timing screen. These overlapping cases add zero project votes.
