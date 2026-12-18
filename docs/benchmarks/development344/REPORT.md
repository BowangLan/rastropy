# Map copies in the H.E.S.S. Crab spectrum analysis

[Source](https://github.com/BowangLan/rastropy/tree/0128059eef6c72d55285ac55a0422a512eae48a8) ·
[Eight matched hosts](https://github.com/BowangLan/rastropy/actions/runs/50356096525) ·
[Protocol](METHOD.md) · [Parity checks](PROOF.md)

Each time is a median across hosts. Speedups use within-host pairs with
95% percentile intervals from 10,000 bootstrap samples. Control compares
two runs of original Astropy. An unstable control withholds the speed
claim even when the raw estimate exceeds one. The two estimators include
the energy slices. Both are part of the full tutorial.

## Elapsed

Prior includes region and WCS copies. Maps adds geometry copies for spectrum maps.

### Tutorial seconds

|Task|Stock|Repeat|Prior|Maps|Stock / Maps|Prior / Maps|Control|vs stock|vs prior|
|---|---:|---:|---:|---:|---|---|---|---|---|
| Full tutorial | 96.0826 | 96.1871 | 9.7383 | 9.6085 | 9.905× [9.678, 10.260] | 1.015× [0.999, 1.024] | 0.999× [0.988, 1.012] | Faster | Inconclusive |
| Both estimators | 88.7635 | 88.8580 | 5.6564 | 5.5353 | 15.938× [15.383, 16.632] | 1.025× [1.013, 1.036] | 0.998× [0.988, 1.012] | Faster | Inconclusive |
| Energy slices | 1.4719 | 1.4782 | 1.1827 | 1.3798 | 1.006× [0.923, 1.154] | 0.819× [0.786, 0.884] | 1.001× [0.990, 1.004] | Inconclusive | Slower |

Prior uses region and WCS copies. Maps enables maps=True in the region scope.

### Standalone seconds

|Task|Stock|Repeat|Prior|Maps|Stock / Maps|Prior / Maps|Control|vs stock|vs prior|
|---|---:|---:|---:|---:|---|---|---|---|---|
| 256 copies | 0.0782 | 0.0772 | 0.0631 | 0.0503 | 1.510× [1.467, 1.588] | 1.260× [1.237, 1.328] | 1.003× [0.978, 1.017] | Faster | Faster |
| 2,048 copies | 0.5976 | 0.5992 | 0.4957 | 0.3914 | 1.529× [1.497, 1.632] | 1.271× [1.256, 1.335] | 1.006× [0.979, 1.032] | Faster | Faster |
| 16,384 copies | 4.7430 | 4.7831 | 3.9279 | 3.1313 | 1.530× [1.502, 1.608] | 1.272× [1.244, 1.345] | 1.008× [0.965, 1.031] | Faster | Faster |

## Process CPU

Prior includes region and WCS copies. Maps adds geometry copies for spectrum maps.

### Tutorial seconds

|Task|Stock|Repeat|Prior|Maps|Stock / Maps|Prior / Maps|Control|vs stock|vs prior|
|---|---:|---:|---:|---:|---|---|---|---|---|
| Full tutorial | 96.0661 | 96.1667 | 9.7370 | 9.6069 | 9.905× [9.677, 10.260] | 1.014× [0.999, 1.024] | 0.999× [0.988, 1.012] | Faster | Inconclusive |
| Both estimators | 88.7478 | 88.8400 | 5.6560 | 5.5351 | 15.936× [15.380, 16.632] | 1.025× [1.013, 1.036] | 0.998× [0.988, 1.012] | Faster | Inconclusive |
| Energy slices | 1.4693 | 1.4752 | 1.1827 | 1.3796 | 1.007× [0.920, 1.154] | 0.819× [0.786, 0.884] | 0.999× [0.993, 1.008] | Inconclusive | Slower |

Prior uses region and WCS copies. Maps enables maps=True in the region scope.

### Standalone seconds

|Task|Stock|Repeat|Prior|Maps|Stock / Maps|Prior / Maps|Control|vs stock|vs prior|
|---|---:|---:|---:|---:|---|---|---|---|---|
| 256 copies | 0.0782 | 0.0772 | 0.0631 | 0.0503 | 1.510× [1.467, 1.589] | 1.260× [1.237, 1.329] | 1.003× [0.978, 1.017] | Faster | Faster |
| 2,048 copies | 0.5976 | 0.5992 | 0.4956 | 0.3914 | 1.529× [1.497, 1.632] | 1.271× [1.256, 1.336] | 1.006× [0.979, 1.032] | Faster | Faster |
| 16,384 copies | 4.7428 | 4.7826 | 3.9276 | 3.1312 | 1.530× [1.501, 1.609] | 1.272× [1.244, 1.345] | 1.008× [0.965, 1.031] | Faster | Faster |

## Timed visits by host

Peak resident memory includes tutorial checks and excludes the standalone loop.

|Slot|Host CPU|WCS component copies|Map copies|Stock MiB|Repeat MiB|Prior MiB|Maps MiB|
|---|---|---:|---:|---:|---:|---:|---:|
| 0 | INTEL(R) XEON(R) PLATINUM 8573C | 4499 | 3399 | 284.7 | 284.6 | 295.3 | 295.0 |
| 1 | AMD EPYC 9V45 96-Core Processor | 4499 | 3399 | 284.3 | 284.5 | 295.6 | 295.0 |
| 2 | Intel(R) Xeon(R) 6975P-C | 4499 | 3399 | 284.5 | 284.5 | 295.7 | 295.3 |
| 3 | INTEL(R) XEON(R) PLATINUM 8573C | 4499 | 3399 | 284.8 | 284.3 | 295.3 | 295.3 |
| 4 | AMD EPYC 9V45 96-Core Processor | 4499 | 3399 | 284.4 | 284.8 | 295.9 | 295.0 |
| 5 | Intel(R) Xeon(R) 6975P-C | 4499 | 3399 | 284.4 | 284.6 | 295.4 | 295.4 |
| 6 | INTEL(R) XEON(R) PLATINUM 8573C | 4499 | 3399 | 284.6 | 284.7 | 295.6 | 295.2 |
| 7 | AMD EPYC 9V74 80-Core Processor | 4499 | 3399 | 284.7 | 284.2 | 295.4 | 294.8 |
