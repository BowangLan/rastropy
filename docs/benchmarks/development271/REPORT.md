# Astroplan observing grids

Measured revision `bf3e281cdfff4c505957daaa86cd996dadc1661f`.
Median wall times in seconds exclude the separate dispatch gates.
The intervals are paired bootstrap percentiles. Peak memory is the largest
timing worker RSS in MiB. The prior scope uses the earlier eviction policy.

| Workload | Arm | Seconds | Stock / arm | 95% interval | MiB | Verdict |
|---|---|---:|---:|---:|---:|---|
| adapted | Stock | 23.0503 | 1.000 | 1.000–1.000 | 176.2 | reference |
| adapted | Control | 22.8374 | 1.009 | 0.990–1.031 | 176.2 | control |
| adapted | Prior scope | 17.9335 | 1.285 | 1.232–1.327 | 177.8 | faster |
| adapted | New scope | 14.1318 | 1.631 | 1.556–1.706 | 177.8 | faster |
| medium | Stock | 2.2645 | 1.000 | 1.000–1.000 | 189.6 | reference |
| medium | Control | 2.2714 | 0.997 | 0.929–1.091 | 190.0 | control |
| medium | Prior scope | 2.2310 | 1.015 | 0.945–1.050 | 193.9 | inconclusive |
| medium | New scope | 1.7728 | 1.277 | 1.145–1.382 | 194.8 | inconclusive |
| medium | Larger batches | 1.6669 | 1.359 | 1.268–1.466 | 203.2 | inconclusive |
| large | Stock | 6.2089 | 1.000 | 1.000–1.000 | 202.5 | reference |
| large | Control | 6.1740 | 1.006 | 0.895–1.058 | 202.6 | control |
| large | Prior scope | 6.2058 | 1.000 | 0.969–1.041 | 206.5 | inconclusive |
| large | New scope | 2.4090 | 2.577 | 2.442–2.665 | 207.5 | inconclusive |
| large | Larger batches | 2.9117 | 2.132 | 2.020–2.222 | 232.6 | inconclusive |
| super | Stock | 22.9382 | 1.000 | 1.000–1.000 | 286.9 | reference |
| super | Control | 22.9239 | 1.001 | 0.954–1.095 | 287.0 | control |
| super | Prior scope | 23.1887 | 0.989 | 0.952–1.056 | 290.8 | inconclusive |
| super | New scope | 5.4401 | 4.217 | 4.124–4.666 | 291.9 | inconclusive |
| super | Larger batches | 9.6771 | 2.370 | 2.237–2.567 | 283.3 | inconclusive |

## Prior scope divided by new scope

| Workload | Ratio | 95% interval | Verdict |
|---|---:|---:|---|
| adapted | 1.269 | 1.209–1.329 | faster |
| medium | 1.258 | 1.154–1.359 | inconclusive |
| large | 2.576 | 2.459–2.685 | inconclusive |
| super | 4.263 | 4.189–4.663 | inconclusive |

## Row counts at the unscored gates

Counts include the one-row ERFA evaluations on full hits. Only calls
entering the exact-date index appear in this table.

| Workload | Routine | Requested | Prior evaluations | New evaluations |
|---|---|---:|---:|---:|
| original | `epv00` | 37,384 | 9,966 | 5,547 |
| original | `pnm06a` | 18,892 | 9,558 | 5,139 |
| adapted | `epv00` | 94,744 | 32,081 | 5,572 |
| adapted | `pnm06a` | 58,972 | 31,669 | 5,160 |
| medium | `epv00` | 8,832 | 8,644 | 4,323 |
| medium | `pnm06a` | 8,832 | 8,644 | 4,323 |
| large | `epv00` | 35,328 | 34,570 | 4,335 |
| large | `pnm06a` | 35,328 | 34,570 | 4,335 |
| super | `epv00` | 141,312 | 138,274 | 4,383 |
| super | `pnm06a` | 141,312 | 138,274 | 4,383 |

## Recorded observations

* original matched a stock raster at the same position for 1 of 2 new-scope plots.
* adapted matched a stock raster at the same position for 72 of 72 new-scope plots.
* medium accepted 14 of 64 proposed windows.
* large accepted 39 of 256 proposed windows.
* super accepted 45 of 1024 proposed windows.
