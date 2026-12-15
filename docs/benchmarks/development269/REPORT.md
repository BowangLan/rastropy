# Repeated WCS grids in 2MASS mosaics

Times are medians in seconds over seven rounds. A and B are independent
stock workers. All intervals use paired 95% bootstrap percentiles.
[Protocol](METHOD.md) · [Worker records](measurements.json) · [Interactive chart](results.html)

| Tiles | A | B | Reuse | A / reuse | Interval | A / B | Interval | Verdict |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| 2 | 4.025 | 4.073 | 3.270 | 1.231× | 1.179–1.340 | 0.988 | 0.931–1.128 | inconclusive |
| 4 | 8.683 | 8.023 | 6.902 | 1.258× | 1.136–1.584 | 1.082 | 0.937–1.349 | inconclusive |
| 8 | 41.079 | 40.194 | 31.502 | 1.304× | 1.092–1.443 | 1.022 | 0.752–1.076 | inconclusive |

First and last are the initial coadd and the final background-matched coadd.
These intervals lie inside the workflow clock. Their medians need not add
to the overall median. RSS is the largest timed worker peak in MiB.

| Tiles | First A / reuse (s) | Last A / reuse (s) | Entries | Hits | Cached MiB | RSS A / B / reuse |
|---|---:|---:|---:|---:|---:|---:|
| 2 | 1.986 / 2.176 | 1.911 / 0.901 | 8 | 8 | 128.5 | 273.5 / 273.6 / 400.2 |
| 4 | 4.097 / 4.494 | 4.502 / 1.994 | 16 | 16 | 257.0 | 328.9 / 329.2 / 572.7 |
| 8 | 8.251 / 9.093 | 7.878 / 3.474 | 32 | 64 | 514.3 | 620.2 / 620.3 / 1204.2 |
