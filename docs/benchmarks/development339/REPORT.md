# FITS table and notebook measurements

[Source a190214](https://github.com/BowangLan/rastropy/tree/a1902145f7c2a3d7d568150ae40b428b8ebf2be7) · [Hosted notebook 50328852437](https://github.com/BowangLan/rastropy/actions/runs/50328852437) · [Method](METHOD.md) · [SHA-256](digests.json)

Ratios use the median of paired times with a 95% bootstrap interval.
Values above one favor Current. An unstable stock repeat rules out a
speed claim for both comparisons. See the method for decision thresholds.

Clocks show medians in **milliseconds**. Values in each group follow
the order **stock / control / previous / current**. The last column
gives the highest observed process RSS in MiB across measured rounds,
including other tasks and verification.

Tables used verified local files after the hosted download timed out
before any table timing. The notebook ran on GitHub and records wall time only.

* [tables.json](tables.json) · AMD EPYC Processor (with IBPB) · 16 measured rounds and one warmup
* [kepler.json](kepler.json) · Intel(R) Xeon(R) 6975P-C · 8 measured rounds and one warmup

## Kepler and SDSS · FITS

| Task | Stock / current | Decision | Previous / current | Increment | Stock / control |
| --- | ---: | --- | ---: | --- | ---: |
| Unpack FITS cards | 1.907 [1.729, 2.243] | Unstable | 2.033 [1.765, 2.310] | Unstable | 0.981 [0.914, 1.078] |
| Read 1 quarter | 0.798 [0.777, 0.877] | Unstable | 0.950 [0.875, 1.017] | Unstable | 1.022 [0.811, 1.117] |
| Read 8 quarters | 1.487 [1.338, 1.649] | Unstable | 1.148 [0.966, 1.294] | Unstable | 0.928 [0.863, 0.982] |
| Read 17 quarters | 1.666 [1.449, 1.791] | Unstable | 1.111 [1.055, 1.327] | Unstable | 0.953 [0.906, 1.041] |
| Read SDSS DR12Q | 1.103 [0.957, 1.286] | Unstable | 1.308 [0.967, 1.539] | Unstable | 0.952 [0.813, 1.002] |

| Task | Wall (ms) | CPU (ms) | RSS (MiB) |
| --- | ---: | ---: | ---: |
| Unpack FITS cards | 380.5690 / 397.5401 / 399.4266 / 199.1803 | 380.4716 / 397.4481 / 388.0171 / 199.0092 | 194.3 / 194.2 / 197.1 / 197.5 |
| Read 1 quarter | 47.1599 / 48.1094 / 57.4207 / 59.0102 | 47.1729 / 48.1259 / 57.4339 / 58.2304 | 194.3 / 194.2 / 197.1 / 197.5 |
| Read 8 quarters | 396.0173 / 422.2385 / 286.1217 / 275.1555 | 394.9301 / 422.1456 / 285.4472 / 274.9458 | 194.3 / 194.2 / 197.1 / 197.5 |
| Read 17 quarters | 858.3698 / 897.8968 / 582.1403 / 520.4051 | 857.7694 / 897.0205 / 579.4868 / 520.0208 | 194.3 / 194.2 / 197.1 / 197.5 |
| Read SDSS DR12Q | 496.1158 / 528.8848 / 610.1873 / 441.5969 | 496.0770 / 528.7250 / 606.5647 / 435.3544 | 194.3 / 194.2 / 197.1 / 197.5 |

## Kepler-69 · Lightkurve

| Task | Stock / current | Decision | Previous / current | Increment | Stock / control |
| --- | ---: | --- | ---: | --- | ---: |
| Full notebook | 1.646 [1.629, 1.656] | Faster | 1.010 [1.007, 1.018] | Inconclusive | 0.999 [0.994, 1.001] |
| Load light curves | 1.163 [1.139, 1.168] | Faster | 1.020 [1.005, 1.026] | Inconclusive | 1.000 [0.987, 1.002] |
| Transit searches | 4.494 [4.469, 4.510] | Faster | 1.012 [1.000, 1.021] | Inconclusive | 0.998 [0.996, 1.006] |

| Task | Wall (ms) | CPU (ms) | RSS (MiB) |
| --- | ---: | ---: | ---: |
| Full notebook | 26441.3246 / 26504.0647 / 16316.3218 / 16081.9441 | — | — |
| Load light curves | 1089.5897 / 1094.6944 / 964.4464 / 952.0791 | — | — |
| Transit searches | 13162.3761 / 13172.7972 / 2978.4853 / 2940.1631 | — | — |
