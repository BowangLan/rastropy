# Minuit normalization fits in the H.E.S.S. Crab spectrum analysis

[Source](https://github.com/BowangLan/rastropy/tree/94d2fb8f83d00f3e57d859bc378b71c3f2b6dc6d) ·
[Eight matched hosts](https://github.com/BowangLan/rastropy/actions/runs/50386205479) ·
[Three sizes](https://github.com/BowangLan/rastropy/actions/runs/50386468678) ·
[Protocol](METHOD.md) · [Parity checks](PROOF.md)

Times are medians of eight hosts for the tutorial and eight rounds on
one host per size for standalone fits. Ratios use the matched visits with
95% percentile intervals from 10,000 bootstrap samples. Control compares
two runs of original Astropy. An unstable control withholds the speed
claim even when the raw estimate exceeds one. The two estimators include
the energy slices and the 132 Minuit fits. All are part of the full
tutorial. The fit clock omits the outer method guard in the tutorial.
Standalone clocks include it and both scopes. Raw ratios remain in
the table for unstable rows.

## Elapsed

Prior includes scans and copies. Batch combines spectra at one Minuit trial value.

### Tutorial seconds

|Task|Stock|Repeat|Prior|Batch|Stock / Batch|Prior / Batch|Control|vs stock|vs prior|
|---|---:|---:|---:|---:|---|---|---|---|---|
| Full tutorial | 100.7897 | 101.0133 | 9.9201 | 9.8683 | 10.213× [9.440, 10.773] | 1.015× [1.004, 1.040] | 1.007× [0.996, 1.025] | Faster | Inconclusive |
| Both estimators | 93.2429 | 93.3927 | 5.7634 | 5.6607 | 16.472× [14.785, 17.492] | 1.029× [1.018, 1.059] | 1.008× [0.996, 1.023] | Faster | Inconclusive |
| Minuit fits | 10.1984 | 10.1981 | 1.3099 | 1.1310 | 8.779× [8.314, 9.030] | 1.175× [1.158, 1.219] | 1.003× [0.994, 1.026] | Faster | Faster |
| Energy slices | 1.5538 | 1.5548 | 1.6459 | 1.6954 | 0.939× [0.804, 1.089] | 0.982× [0.964, 1.041] | 1.001× [0.993, 1.017] | Inconclusive | Inconclusive |

Prior enables WStat and shared covariance. Batch adds minuit_batch=True.

### Standalone seconds

|Task|Stock|Repeat|Prior|Batch|Stock / Batch|Prior / Batch|Control|vs stock|vs prior|
|---|---:|---:|---:|---:|---|---|---|---|---|
| 4 spectra | 0.1394 | 0.1396 | 0.0246 | 0.0216 | 6.462× [6.425, 6.521] | 1.139× [1.129, 1.162] | 0.995× [0.991, 1.006] | Faster | Faster |
| 32 spectra | 0.3752 | 0.3756 | 0.0778 | 0.0710 | 5.291× [5.267, 5.337] | 1.096× [1.094, 1.104] | 0.998× [0.995, 1.003] | Faster | Faster |
| 256 spectra | 4.3410 | 4.3491 | 0.8080 | 0.7222 | 6.007× [5.979, 6.019] | 1.119× [1.118, 1.121] | 0.999× [0.995, 1.000] | Faster | Faster |

## Process CPU

Prior includes scans and copies. Batch combines spectra at one Minuit trial value.

### Tutorial seconds

|Task|Stock|Repeat|Prior|Batch|Stock / Batch|Prior / Batch|Control|vs stock|vs prior|
|---|---:|---:|---:|---:|---|---|---|---|---|
| Full tutorial | 100.7654 | 100.9834 | 9.9171 | 9.8665 | 10.213× [9.440, 10.772] | 1.016× [1.004, 1.039] | 1.008× [0.996, 1.025] | Faster | Inconclusive |
| Both estimators | 93.2215 | 93.3645 | 5.7629 | 5.6602 | 16.470× [14.784, 17.487] | 1.029× [1.018, 1.059] | 1.008× [0.996, 1.023] | Faster | Inconclusive |
| Minuit fits | 10.1965 | 10.1953 | 1.3098 | 1.1309 | 8.778× [8.314, 9.030] | 1.174× [1.158, 1.219] | 1.003× [0.994, 1.025] | Faster | Faster |
| Energy slices | 1.5516 | 1.5493 | 1.6458 | 1.6952 | 0.939× [0.804, 1.086] | 0.982× [0.966, 1.041] | 1.006× [0.992, 1.017] | Inconclusive | Inconclusive |

Prior enables WStat and shared covariance. Batch adds minuit_batch=True.

### Standalone seconds

|Task|Stock|Repeat|Prior|Batch|Stock / Batch|Prior / Batch|Control|vs stock|vs prior|
|---|---:|---:|---:|---:|---|---|---|---|---|
| 4 spectra | 0.1394 | 0.1396 | 0.0246 | 0.0216 | 6.459× [6.424, 6.521] | 1.139× [1.129, 1.162] | 0.995× [0.991, 1.006] | Faster | Faster |
| 32 spectra | 0.3752 | 0.3756 | 0.0778 | 0.0709 | 5.291× [5.266, 5.338] | 1.096× [1.094, 1.104] | 0.998× [0.995, 1.003] | Faster | Faster |
| 256 spectra | 4.3407 | 4.3489 | 0.8079 | 0.7221 | 6.007× [5.978, 6.019] | 1.119× [1.118, 1.121] | 0.999× [0.995, 1.000] | Faster | Faster |

## Timed visits by host

Peak resident memory includes tutorial checks and excludes the standalone loop.

|Slot|Host CPU|Objective calls|Batched|Stock MiB|Repeat MiB|Prior MiB|Batch MiB|
|---|---|---:|---:|---:|---:|---:|---:|
| 0 | AMD EPYC 9V45 96-Core Processor | 2446 | 2311 | 284.8 | 284.8 | 295.2 | 295.0 |
| 1 | AMD EPYC 9V74 80-Core Processor | 2446 | 2311 | 284.7 | 284.4 | 295.2 | 295.3 |
| 2 | Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz | 2446 | 2311 | 284.7 | 284.4 | 294.9 | 295.4 |
| 3 | Intel(R) Xeon(R) 6975P-C | 2446 | 2311 | 284.3 | 284.8 | 295.3 | 294.9 |
| 4 | AMD EPYC 9V74 80-Core Processor | 2446 | 2311 | 284.8 | 284.4 | 295.1 | 295.3 |
| 5 | INTEL(R) XEON(R) PLATINUM 8573C | 2446 | 2311 | 284.4 | 284.8 | 295.1 | 295.1 |
| 6 | AMD EPYC 9V45 96-Core Processor | 2446 | 2311 | 284.7 | 284.7 | 295.1 | 295.5 |
| 7 | AMD EPYC 7763 64-Core Processor | 2608 | 2475 | 284.9 | 285.0 | 294.6 | 295.0 |

## Standalone optimization runs

Peak memory covers all visits, preparation and checks in each process.

|Spectra|Host CPU|Evaluations per fit|Batched|Peak MiB|
|---:|---|---:|---:|---:|
| 4 | AMD EPYC 7763 64-Core Processor | 19 | 18 | 259.8 |
| 32 | Intel(R) Xeon(R) 6975P-C | 19 | 18 | 260.5 |
| 256 | Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz | 21 | 20 | 354.8 |
