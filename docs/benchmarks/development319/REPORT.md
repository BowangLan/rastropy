# Bootstrap estimates from SDSS spectra

Each time is a median in milliseconds. The speedup columns compare the
named implementation with Rastropy. A value above one favors Rastropy.
Brackets give the 95% interval for the median paired ratio across twelve
rounds. A dash withholds both speedup comparisons when the stock repeat
interval extends outside 0.95–1.05. Its times remain visible.

[Protocol and cuts](METHOD.md) · [Numerical contract](PROOF.md) · [Hosted runs](https://github.com/BowangLan/rastropy/actions/runs/50236589121)

The [measured revision](https://github.com/BowangLan/rastropy/commit/70bb8014ebd4212dc112bd63ff172261dd556e8d) used Astropy 7.2.4, NumPy 2.5.5
and a release wheel. Prepared calls use 10,000 resamples. The file job
computes 1,000 median estimates per bin and exports their percentiles.
Each tier used its own runner. Compare implementations within each row.

## Medium

The prepared bin has 16 spectra. The file job draws 7,441,000
indices across 1 bin. The CPU was an AMD EPYC 7763 64-Core Processor.

| Case | Astropy | Rastropy | NumPy | Astropy / Rastropy | NumPy / Rastropy | Stock repeat interval |
|---|---:|---:|---:|---:|---:|---:|
| Median | 193.464 | 0.978 | 3.966 | — | — | [1.0442, 1.0542] |
| Mean | 79.589 | 1.018 | 1.015 | 78.29× [77.24, 79.93] | 1.00× [0.98, 1.02] | [1.0162, 1.0306] |
| Standard deviation | 171.138 | 1.315 | 1.460 | 129.81× [129.13, 130.95] | 1.11× [1.10, 1.14] | [1.0066, 1.0177] |
| FITS to ECSV | 210.270 | 99.953 | 232.206 | 2.10× [2.09, 2.12] | 2.32× [2.31, 2.33] | [1.0079, 1.0152] |

[Raw rounds](medium.json) · Peak RSS in MiB was 196.9 for Astropy,
196.7 for the repeat, 196.8 for NumPy and 202.0 for Rastropy.

## Large

The prepared bin has 64 spectra. The file job draws 55,027,000
indices across 8 bins. The CPU was an AMD EPYC 9V74 80-Core Processor.

| Case | Astropy | Rastropy | NumPy | Astropy / Rastropy | NumPy / Rastropy | Stock repeat interval |
|---|---:|---:|---:|---:|---:|---:|
| Median | 125.691 | 3.086 | 14.562 | 40.69× [40.58, 41.03] | 4.69× [4.64, 4.74] | [0.9856, 0.9966] |
| Mean | 57.694 | 2.678 | 3.642 | 21.61× [21.45, 21.80] | 1.36× [1.32, 1.39] | [0.9984, 1.0117] |
| Standard deviation | 108.878 | 2.939 | 6.654 | 36.88× [36.37, 37.31] | 2.25× [2.22, 2.29] | [0.9845, 0.9952] |
| FITS to ECSV | 1,117.376 | 466.802 | 1,398.274 | 2.40× [2.38, 2.41] | 2.99× [2.94, 3.01] | [0.9960, 1.0013] |

[Raw rounds](large.json) · Peak RSS in MiB was 197.4 for Astropy,
197.0 for the repeat, 197.4 for NumPy and 202.5 for Rastropy.

## Super

The prepared bin has 7,441 spectra. The file job draws 283,225,000
indices across 199 bins. The CPU was an AMD EPYC 7763 64-Core Processor.

| Case | Astropy | Rastropy | NumPy | Astropy / Rastropy | NumPy / Rastropy | Stock repeat interval |
|---|---:|---:|---:|---:|---:|---:|
| Median | 1,603.428 | 552.045 | 1,864.718 | 2.90× [2.89, 2.91] | 3.37× [3.37, 3.47] | [0.9941, 0.9999] |
| Mean | 531.315 | 445.699 | 437.506 | 1.19× [1.19, 1.19] | 0.98× [0.98, 0.99] | [0.9917, 0.9998] |
| Standard deviation | 692.542 | 469.370 | 998.312 | 1.47× [1.47, 1.48] | 2.12× [2.11, 2.13] | [0.9908, 0.9983] |
| FITS to ECSV | 10,750.888 | 3,384.443 | 8,638.262 | 3.18× [3.17, 3.19] | 2.56× [2.53, 2.60] | [0.9974, 1.0040] |

[Raw rounds](super.json) · Peak RSS in MiB was 198.9 for Astropy,
198.6 for the repeat, 198.9 for NumPy and 201.5 for Rastropy.
