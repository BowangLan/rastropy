# SDSS catalog headers and redshift maps

Times are medians in milliseconds per call or per job. The image constructor
includes stripping. The file job includes 20 image constructors. Do not add
the three timings. The Copy column enables only accelerated header copying. The Both
column adds structural header edits to that same wheel. See the [timing plan](METHOD.md)
and [scope and limitations](PROOF.md).

| Input | Clock | Stock | Stock repeat | Copy | Both |
|---|---|---:|---:|---:|---:|
| DR12Q superset | Header.strip() | 0.4964 | 0.4944 | 0.4950 | 0.0536 |
| DR12Q superset | PrimaryHDU | 0.8988 | 0.8913 | 0.7819 | 0.3385 |
| DR12Q superset | 20 FITS maps | 81.7713 | 81.9932 | 79.4169 | 70.9327 |
| DR16Q main | Header.strip() | 8.7447 | 8.7524 | 8.8683 | 0.1865 |
| DR16Q main | PrimaryHDU | 10.0475 | 10.2454 | 9.6108 | 0.8530 |
| DR16Q main | 20 FITS maps | 486.4740 | 491.3058 | 479.1122 | 303.1760 |
| DR16Q superset | Header.strip() | 2.0448 | 2.0388 | 2.0199 | 0.1252 |
| DR16Q superset | PrimaryHDU | 2.6391 | 2.6412 | 2.3849 | 0.4694 |
| DR16Q superset | 20 FITS maps | 205.8571 | 203.6620 | 199.1238 | 157.7751 |

## Within-round speedups

Median ratio with 95% paired bootstrap interval. Ratios above one favor
the denominator. The control compares stock with its unmodified repeat.
Withhold both speedups if that interval exceeds the 5% tolerance.

| Input | Clock | Stock / repeat | Stock / both | Decision | Copy / both | Decision |
|---|---|---:|---:|---|---:|---|
| DR12Q superset | Header.strip() | 1.003 [0.996, 1.014] | 9.255 [9.114, 9.306] | Faster | 9.221 [9.097, 9.287] | Faster |
| DR12Q superset | PrimaryHDU | 1.008 [0.999, 1.015] | 2.670 [2.638, 2.692] | Faster | 2.315 [2.284, 2.347] | Faster |
| DR12Q superset | 20 FITS maps | 0.996 [0.993, 1.004] | 1.154 [1.144, 1.160] | Faster | 1.121 [1.113, 1.126] | Faster |
| DR16Q main | Header.strip() | 0.998 [0.995, 1.006] | 47.152 [41.777, 52.949] | Faster | 47.246 [42.406, 54.582] | Faster |
| DR16Q main | PrimaryHDU | 0.985 [0.980, 0.994] | 11.834 [11.725, 11.920] | Faster | 11.197 [11.017, 11.374] | Faster |
| DR16Q main | 20 FITS maps | 0.989 [0.983, 0.996] | 1.610 [1.597, 1.625] | Faster | 1.591 [1.570, 1.600] | Faster |
| DR16Q superset | Header.strip() | 1.006 [0.985, 1.018] | 16.284 [14.684, 16.749] | Faster | 16.056 [14.857, 16.973] | Faster |
| DR16Q superset | PrimaryHDU | 0.998 [0.987, 1.014] | 5.732 [5.551, 5.812] | Faster | 5.130 [5.064, 5.221] | Faster |
| DR16Q superset | 20 FITS maps | 0.999 [0.991, 1.008] | 1.296 [1.286, 1.315] | Faster | 1.258 [1.252, 1.267] | Faster |

## Process CPU milliseconds

| Input | Clock | Stock | Stock repeat | Copy | Both |
|---|---|---:|---:|---:|---:|
| DR12Q superset | Header.strip() | 0.4950 | 0.4928 | 0.4925 | 0.0543 |
| DR12Q superset | PrimaryHDU | 0.8981 | 0.8910 | 0.7813 | 0.3381 |
| DR12Q superset | 20 FITS maps | 81.7681 | 81.9903 | 79.4144 | 70.9184 |
| DR16Q main | Header.strip() | 8.7443 | 8.7523 | 8.8675 | 0.1869 |
| DR16Q main | PrimaryHDU | 10.0467 | 10.2458 | 9.6108 | 0.8534 |
| DR16Q main | 20 FITS maps | 486.4298 | 491.2871 | 479.0711 | 303.1548 |
| DR16Q superset | Header.strip() | 2.0455 | 2.0395 | 2.0206 | 0.1257 |
| DR16Q superset | PrimaryHDU | 2.6397 | 2.6412 | 2.3854 | 0.4697 |
| DR16Q superset | 20 FITS maps | 205.7981 | 203.6087 | 199.1016 | 157.6887 |

## Input checks and resources

Every visit matched the reference output and the independent histogram.
Each peak is the maximum sampled worker high-water mark in MiB, including
warmup and prior checks. The controller computed the reference histogram
before launching the workers, so its high-water mark can also carry over.
All four readings agree on each host. These numbers cannot distinguish
memory use between arms. File sizes and column counts are in the plan.

| Raw observations | Rows binned | CPU | Stock | Stock repeat | Copy | Both |
|---|---:|---|---:|---:|---:|---:|
| [DR12Q superset](medium.json) | 431,105 | AMD EPYC 9V45 96-Core Processor | 293.9 | 293.9 | 293.9 | 293.9 |
| [DR16Q main](large.json) | 675,502 | AMD EPYC 9V74 80-Core Processor | 3,357.8 | 3,357.8 | 3,357.8 | 3,357.8 |
| [DR16Q superset](super.json) | 1,155,658 | AMD EPYC 9V45 96-Core Processor | 4,830.8 | 4,830.8 | 4,830.8 | 4,830.8 |

* DR12Q superset at [`aa2632ff6`](https://github.com/BowangLan/rastropy/commit/aa2632ff63c7d8a478654dea076966a140dd71b5)
* DR16Q main at [`aa2632ff6`](https://github.com/BowangLan/rastropy/commit/aa2632ff63c7d8a478654dea076966a140dd71b5)
* DR16Q superset at [`1b5551341`](https://github.com/BowangLan/rastropy/commit/1b5551341a6c76c300ec404bdcf28899a3c551b3)
