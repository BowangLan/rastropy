# Palomar CCD measurements

[Source da69ae2](https://github.com/BowangLan/rastropy/tree/da69ae2885befcf760ec776df75982a0cc0db72a) · [Hosted run 50330271371](https://github.com/BowangLan/rastropy/actions/runs/50330271371) · [Method](METHOD.md) · [SHA-256](digests.json)

Ratios use the median of paired times with a 95% bootstrap interval.
Values above one favor Current. An unstable stock repeat rules out a
speed claim for both comparisons. See the method for decision thresholds.

Clocks show medians in **milliseconds**. Values in each group follow
the order **stock / control / previous / current**. The last column
gives the highest observed process RSS in MiB across measured rounds,
including other tasks and verification.

* [medium.json](medium.json) · AMD EPYC 7763 64-Core Processor · 12 measured rounds and one warmup
* [large.json](large.json) · AMD EPYC 9V45 96-Core Processor · 12 measured rounds and one warmup
* [super.json](super.json) · AMD EPYC 9V45 96-Core Processor · 12 measured rounds and one warmup

## Header.copy()

| Task | Stock / current | Decision | Previous / current | Increment | Stock / control |
| --- | ---: | --- | ---: | --- | ---: |
| 1 frame | 3.760 [3.725, 3.773] | Unstable | 3.596 [3.536, 3.635] | Unstable | 1.054 [1.049, 1.060] |
| 6 frames | 3.704 [3.623, 3.802] | Faster | 3.668 [3.642, 3.744] | Faster | 1.013 [0.997, 1.049] |
| 14 frames | 3.055 [2.976, 3.089] | Faster | 3.058 [3.008, 3.111] | Faster | 1.004 [0.976, 1.021] |

| Task | Wall (ms) | CPU (ms) | RSS (MiB) |
| --- | ---: | ---: | ---: |
| 1 frame | 0.1192 / 0.1133 / 0.1142 / 0.0318 | 0.1193 / 0.1133 / 0.1140 / 0.0318 | 190.3 / 190.3 / 176.2 / 176.3 |
| 6 frames | 0.4236 / 0.4152 / 0.4214 / 0.1144 | 0.4234 / 0.4154 / 0.4216 / 0.1145 | 436.1 / 436.1 / 422.1 / 422.2 |
| 14 frames | 0.9833 / 0.9805 / 0.9901 / 0.3264 | 0.9838 / 0.9809 / 0.9906 / 0.3267 | 830.2 / 830.0 / 816.0 / 816.2 |

## CCDData.to_hdu()

| Task | Stock / current | Decision | Previous / current | Increment | Stock / control |
| --- | ---: | --- | ---: | --- | ---: |
| 1 frame | 1.202 [1.191, 1.219] | Faster | 1.193 [1.186, 1.203] | Faster | 1.010 [1.005, 1.019] |
| 6 frames | 1.236 [1.202, 1.250] | Faster | 1.263 [1.236, 1.275] | Faster | 1.021 [1.007, 1.049] |
| 14 frames | 1.202 [1.166, 1.235] | Faster | 1.196 [1.186, 1.212] | Faster | 1.001 [0.983, 1.027] |

| Task | Wall (ms) | CPU (ms) | RSS (MiB) |
| --- | ---: | ---: | ---: |
| 1 frame | 0.9503 / 0.9379 / 0.9470 / 0.7919 | 0.9505 / 0.9381 / 0.9472 / 0.7921 | 190.3 / 190.3 / 176.2 / 176.3 |
| 6 frames | 3.2098 / 3.1230 / 3.2462 / 2.5926 | 3.2114 / 3.1246 / 3.2476 / 2.5944 | 436.1 / 436.1 / 422.1 / 422.2 |
| 14 frames | 7.2411 / 7.3254 / 7.3202 / 6.0959 | 7.2454 / 7.3314 / 7.3253 / 6.1018 | 830.2 / 830.0 / 816.0 / 816.2 |

## Read, write and verify

| Task | Stock / current | Decision | Previous / current | Increment | Stock / control |
| --- | ---: | --- | ---: | --- | ---: |
| 1 frame | 1.231 [1.226, 1.240] | Faster | 0.994 [0.989, 0.998] | Inconclusive | 1.000 [0.996, 1.005] |
| 6 frames | 1.378 [1.275, 1.402] | Faster | 0.996 [0.930, 1.019] | Inconclusive | 1.004 [0.976, 1.019] |
| 14 frames | 1.373 [1.358, 1.386] | Faster | 1.000 [0.973, 1.017] | Inconclusive | 0.996 [0.985, 1.013] |

| Task | Wall (ms) | CPU (ms) | RSS (MiB) |
| --- | ---: | ---: | ---: |
| 1 frame | 104.1335 / 104.3306 / 84.0005 / 84.5282 | 104.1310 / 104.3166 / 83.9991 / 84.5337 | 190.3 / 190.3 / 176.2 / 176.3 |
| 6 frames | 478.3458 / 481.7207 / 344.3552 / 347.7338 | 478.3148 / 481.1366 / 344.3174 / 347.7071 | 436.1 / 436.1 / 422.1 / 422.2 |
| 14 frames | 1039.6105 / 1043.8557 / 753.5649 / 756.0339 | 1039.3950 / 1043.7079 / 752.9184 / 756.0055 | 830.2 / 830.0 / 816.0 / 816.2 |
