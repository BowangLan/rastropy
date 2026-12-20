# Gaia DR3 motion in Astropy and Lightkurve

[Charts](README.md) · [Method](METHOD.md) · [Parity](PROOF.md)
· [Measured revision](https://github.com/BowangLan/rastropy/tree/7e2f6d0311c774337adff5865f4fae18763ed83c) · [Hosted run](https://github.com/BowangLan/rastropy/actions/runs/50594539933)

Each time is a median in milliseconds. Speedup is the median of
Astropy / Rastropy ratios within matched rounds, with a 95% bootstrap
interval. A stock repeat interval extending beyond 0.95–1.05 withholds
the comparison. A faster verdict also needs a median above 1.05 and
an interval above 1. Individual medians need not give the paired ratio.

The FITS job includes Lightkurve's no-distance correction. The last
two rows at each size are separate method measurements on prepared
directions. They overlap. Never add these times together. Converting
the data, accessing a cached frame and propagating positions are
different operations.

| Stars | Rounds | Operation | Astropy | Repeat | Rastropy | Speedup | Stock / repeat | Verdict |
|---:|---:|---|---:|---:|---:|---|---|---|
| 16,384 | 36 | FITS → FITS | 31.564 | 31.142 | 27.688 | 1.140× [1.136, 1.148] | 1.010× [1.004, 1.017] | Faster |
| 16,384 | 36 | Lightkurve correction | 23.431 | 23.201 | 19.654 | 1.195× [1.187, 1.203] | 1.007× [1.004, 1.011] | Faster |
| 16,384 | 36 | apply_space_motion | 19.604 | 19.321 | 16.814 | 1.160× [1.153, 1.168] | 1.006× [0.999, 1.015] | Faster |
| 16,384 | 36 | represent_as | 6.524 | 6.470 | 1.621 | 4.041× [4.013, 4.072] | 1.009× [0.998, 1.016] | Faster |
| 131,072 | 30 | FITS → FITS | 159.710 | 158.712 | 140.895 | 1.135× [1.132, 1.139] | 1.009× [0.999, 1.011] | Faster |
| 131,072 | 30 | Lightkurve correction | 143.985 | 143.272 | 125.725 | 1.147× [1.142, 1.149] | 1.007× [0.999, 1.010] | Faster |
| 131,072 | 30 | apply_space_motion | 122.801 | 122.798 | 110.507 | 1.109× [1.102, 1.115] | 1.000× [0.994, 1.005] | Faster |
| 131,072 | 30 | represent_as | 38.019 | 37.846 | 10.470 | 3.625× [3.593, 3.653] | 0.999× [0.987, 1.008] | Faster |
| 613,898 | 18 | FITS → FITS | 671.887 | 674.800 | 603.217 | 1.112× [1.105, 1.115] | 0.994× [0.988, 1.001] | Faster |
| 613,898 | 18 | Lightkurve correction | 634.532 | 636.480 | 570.138 | 1.111× [1.105, 1.115] | 0.998× [0.988, 1.001] | Faster |
| 613,898 | 18 | apply_space_motion | 577.974 | 582.564 | 523.222 | 1.105× [1.099, 1.107] | 0.993× [0.989, 0.997] | Faster |
| 613,898 | 18 | represent_as | 180.377 | 180.406 | 50.246 | 3.590× [3.562, 3.618] | 0.995× [0.987, 1.012] | Faster |
| 6,306,468 | 12 | FITS → FITS | 6,803.029 | 7,009.963 | 6,092.269 | 1.114× [1.109, 1.120] | 0.970× [0.969, 0.977] | Faster |
| 6,306,468 | 12 | Lightkurve correction | 6,568.049 | 6,764.531 | 5,868.193 | 1.116× [1.111, 1.123] | 0.970× [0.969, 0.977] | Faster |
| 6,306,468 | 12 | apply_space_motion | 5,999.810 | 5,994.644 | 5,409.118 | 1.108× [1.104, 1.111] | 1.001× [0.997, 1.002] | Faster |
| 6,306,468 | 12 | represent_as | 1,876.479 | 1,882.394 | 525.534 | 3.568× [3.535, 3.608] | 1.000× [0.991, 1.009] | Faster |

## Process CPU diagnostics

The same visits, in CPU milliseconds. Only elapsed time determines the verdict.

| Stars | Operation | Astropy | Repeat | Rastropy | CPU ratio [95%] |
|---:|---|---:|---:|---:|---|
| 16,384 | FITS → FITS | 31.568 | 31.145 | 27.685 | 1.141× [1.136, 1.147] |
| 16,384 | Lightkurve correction | 23.435 | 23.205 | 19.645 | 1.195× [1.187, 1.203] |
| 16,384 | apply_space_motion | 19.608 | 19.324 | 16.819 | 1.160× [1.153, 1.168] |
| 16,384 | represent_as | 6.528 | 6.474 | 1.625 | 4.034× [4.007, 4.065] |
| 131,072 | FITS → FITS | 159.467 | 158.685 | 140.895 | 1.134× [1.132, 1.138] |
| 131,072 | Lightkurve correction | 143.841 | 143.260 | 125.730 | 1.146× [1.142, 1.149] |
| 131,072 | apply_space_motion | 122.795 | 122.799 | 110.511 | 1.109× [1.102, 1.115] |
| 131,072 | represent_as | 37.872 | 37.851 | 10.473 | 3.624× [3.592, 3.652] |
| 613,898 | FITS → FITS | 671.247 | 674.749 | 603.168 | 1.112× [1.105, 1.116] |
| 613,898 | Lightkurve correction | 634.382 | 636.460 | 570.033 | 1.111× [1.106, 1.115] |
| 613,898 | apply_space_motion | 577.950 | 582.527 | 523.227 | 1.105× [1.100, 1.107] |
| 613,898 | represent_as | 180.265 | 180.426 | 50.262 | 3.590× [3.561, 3.609] |
| 6,306,468 | FITS → FITS | 6,801.803 | 7,004.892 | 6,087.774 | 1.114× [1.109, 1.121] |
| 6,306,468 | Lightkurve correction | 6,567.790 | 6,759.686 | 5,863.971 | 1.116× [1.112, 1.124] |
| 6,306,468 | apply_space_motion | 5,998.550 | 5,992.820 | 5,407.576 | 1.108× [1.104, 1.111] |
| 6,306,468 | represent_as | 1,874.104 | 1,881.584 | 525.694 | 3.564× [3.533, 3.604] |

## Memory and outputs

All visits used logical CPU 0 on AMD EPYC 7763 64-Core Processor,
Python 3.12.16, Astropy 7.2.4, PyERFA 2.0.1.5, NumPy 2.5.5
and Lightkurve 2.6.0. Peak RSS in MiB includes imports, checks and
allocations retained within a worker across visits. The two status
columns count the direct ERFA results per pass. Status 1 includes
a distance override and 5 is a combined warning. The propagated
positions use no measured distance or radial velocity.

| Raw visits | Blocks | Astropy | Repeat | Rastropy | Status 1 | Status 5 | FITS output bytes |
|---|---:|---:|---:|---:|---:|---:|---:|
| [standard](standard.json) | 1 | 261.4 | 261.5 | 264.6 | 16,383 | 1 | 400,320 |
| [medium](medium.json) | 1 | 306.3 | 306.1 | 306.1 | 131,059 | 13 | 3,153,600 |
| [large](large.json) | 5 | 331.5 | 331.6 | 333.8 | 613,827 | 71 | 14,739,840 |
| [super](super.json) | 49 | 691.4 | 692.0 | 693.6 | 6,305,804 | 664 | 151,361,280 |

The checks compare every visit with [the reference records](reference.jsonl).
The [source manifest](input.jsonl) and [run identifiers](pins.json)
allow the raw trial files to be verified separately. These are four
prefixes from a particular selection of the sky on one machine.
They add no votes to the ten-project denominator.
