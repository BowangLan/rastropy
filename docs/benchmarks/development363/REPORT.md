# Earth-fixed coordinates · Astropy and Rastropy

[Charts](README.md) · [Protocol](METHOD.md) · [Parity](PROOF.md)
· [Source](https://github.com/BowangLan/rastropy/tree/a69727dbeeb95436771500c192fa2603c3c15976) · [Run](https://github.com/BowangLan/rastropy/actions/runs/50587196402)

Times are medians in milliseconds. Each speedup is the median of
paired Astropy / Rastropy ratios with a 95% bootstrap interval.
Stock and repeat both run unmodified Astropy. If their interval reaches
outside 0.95–1.05 we withhold the ratio. The file job is the primary
outcome. The registry or track conversion clock is already part of
the job time. The two isolated observatory clocks use prepared inputs.

All 540 measured file jobs and 15 warm-ups reproduced the
[expected bytes](expected.json) and [independent row digests](reference.jsonl).
For each tier the three workers share a single logical CPU. Peak RSS
includes setup and earlier checks. Process CPU time is a diagnostic.

The first [one-week](https://github.com/BowangLan/rastropy/actions/runs/50587196402/job/156092969941)
and [four-week](https://github.com/BowangLan/rastropy/actions/runs/50587196402/job/156092969891)
one-second downloads failed to connect to HEASARC before measurement.
Only those two tasks restarted on the same revision. All first completed
measurements are included. At 2,042,312 rows the full job's unrounded
median ratio was 1.05037, just above the 1.05 decision threshold.
Different tiers used separate machines.

## Observatories · 113 positions

[48 rounds](sites.json) · Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz

| Wall clock | Astropy | Repeat | Rastropy | Speedup | Stock / repeat | Result |
|---|---:|---:|---:|---:|---:|---|
| JSON → ECSV | 25.9069 | 25.8718 | 10.3618 | 2.497× [2.478, 2.511] | 1.002× [0.996, 1.005] | Faster |
| SiteRegistry.from_json | 20.8145 | 20.7553 | 5.4244 | 3.834× [3.807, 3.857] | 1.001× [0.997, 1.005] | Faster |
| 113 scalar calls | 17.7368 | 17.7089 | 2.2687 | 7.805× [7.762, 7.854] | 1.002× [0.998, 1.009] | Faster |
| One vector call | 0.1776 | 0.1782 | 0.0232 | 7.685× [7.596, 7.731] | 0.999× [0.988, 1.003] | Faster |

**Changing the call in Astropy alone** gave 99.921× [99.401, 100.225] (faster) for 113 individual positions versus one vector. Each vector visit averages 31 batches. The result has the same position values. Registry construction, names and aliases are outside this comparison.

| CPU clock | Astropy | Repeat | Rastropy | Paired ratio |
|---|---:|---:|---:|---:|
| JSON → ECSV | 25.9106 | 25.8756 | 10.3663 | 2.497× [2.477, 2.509] |
| SiteRegistry.from_json | 20.8163 | 20.7596 | 5.4285 | 3.831× [3.803, 3.853] |
| 113 scalar calls | 17.7329 | 17.7013 | 2.2706 | 7.793× [7.754, 7.849] |
| One vector call | 0.1777 | 0.1784 | 0.0232 | 7.680× [7.591, 7.724] |

Peak RSS was 81.1 MiB for Astropy, 80.9 MiB for its repeat and 107.6 MiB for Rastropy.

The registry matched 407 names and 324 keys. The ECSV file was 10,631 bytes.

## LAT week 510 · 17,061 positions

[48 rounds](standard.json) · AMD EPYC 9V45 96-Core Processor

| Wall clock | Astropy | Repeat | Rastropy | Speedup | Stock / repeat | Result |
|---|---:|---:|---:|---:|---:|---|
| FITS → FITS | 10.2828 | 10.3033 | 9.9875 | 1.029× [1.026, 1.040] | 0.999× [0.991, 1.009] | Inconclusive |
| from_geodetic | 0.8478 | 0.8505 | 0.4821 | 1.756× [1.734, 1.804] | 0.996× [0.988, 1.016] | Faster |

| CPU clock | Astropy | Repeat | Rastropy | Paired ratio |
|---|---:|---:|---:|---:|
| FITS → FITS | 10.2868 | 10.3072 | 9.9916 | 1.030× [1.026, 1.040] |
| from_geodetic | 0.8518 | 0.8542 | 0.4853 | 1.752× [1.728, 1.801] |

Peak RSS was 81.2 MiB for Astropy, 81.8 MiB for its repeat and 110.0 MiB for Rastropy.

The FITS file was 688,320 bytes. Both paths preserved all 106 gaps.

## LAT week 500 · 509,780 positions

[36 rounds](medium.json) · AMD EPYC 9V74 80-Core Processor

| Wall clock | Astropy | Repeat | Rastropy | Speedup | Stock / repeat | Result |
|---|---:|---:|---:|---:|---:|---|
| FITS → FITS | 246.6158 | 247.1504 | 218.6234 | 1.128× [1.123, 1.131] | 0.998× [0.989, 1.003] | Faster |
| from_geodetic | 33.2017 | 32.4730 | 17.5841 | 1.884× [1.875, 1.892] | 1.023× [1.019, 1.027] | Faster |

| CPU clock | Astropy | Repeat | Rastropy | Paired ratio |
|---|---:|---:|---:|---:|
| FITS → FITS | 246.5891 | 247.1269 | 218.6042 | 1.128× [1.123, 1.132] |
| from_geodetic | 33.2073 | 32.4714 | 17.5749 | 1.886× [1.877, 1.893] |

Peak RSS was 257.2 MiB for Astropy, 257.0 MiB for its repeat and 283.1 MiB for Rastropy.

The FITS file was 20,399,040 bytes. Both paths preserved all 106 gaps.

## LAT weeks 500–503 · 2,042,312 positions

[24 rounds](large.json) · INTEL(R) XEON(R) PLATINUM 8573C

| Wall clock | Astropy | Repeat | Rastropy | Speedup | Stock / repeat | Result |
|---|---:|---:|---:|---:|---:|---|
| FITS → FITS | 873.3765 | 876.2667 | 828.2752 | 1.050× [1.038, 1.069] | 0.998× [0.991, 1.011] | Faster |
| from_geodetic | 97.7002 | 97.4550 | 51.8097 | 1.888× [1.875, 1.900] | 1.004× [0.999, 1.009] | Faster |

| CPU clock | Astropy | Repeat | Rastropy | Paired ratio |
|---|---:|---:|---:|---:|
| FITS → FITS | 873.3429 | 876.2595 | 827.5337 | 1.051× [1.038, 1.069] |
| from_geodetic | 97.6970 | 97.4515 | 51.8182 | 1.888× [1.875, 1.900] |

Peak RSS was 469.9 MiB for Astropy, 468.8 MiB for its repeat and 418.4 MiB for Rastropy.

The FITS file was 81,699,840 bytes. Both paths preserved all 425 gaps.

## LAT weeks 500–507 · 4,076,144 positions

[24 rounds](super.json) · Intel(R) Xeon(R) 6975P-C

| Wall clock | Astropy | Repeat | Rastropy | Speedup | Stock / repeat | Result |
|---|---:|---:|---:|---:|---:|---|
| FITS → FITS | 1,429.0951 | 1,420.3995 | 1,347.5332 | 1.059× [1.046, 1.067] | 1.004× [0.996, 1.008] | Faster |
| from_geodetic | 153.7750 | 153.5272 | 80.9021 | 1.900× [1.895, 1.908] | 1.003× [0.999, 1.004] | Faster |

| CPU clock | Astropy | Repeat | Rastropy | Paired ratio |
|---|---:|---:|---:|---:|
| FITS → FITS | 1,428.9549 | 1,420.2601 | 1,347.0488 | 1.059× [1.048, 1.068] |
| from_geodetic | 153.7735 | 153.5141 | 80.9075 | 1.900× [1.895, 1.908] |

Peak RSS was 811.2 MiB for Astropy, 810.8 MiB for its repeat and 838.5 MiB for Rastropy.

The FITS file was 163,054,080 bytes. Both paths preserved all 852 gaps.

See the [run IDs and checksums for the recorded files and wheels](pins.json).
