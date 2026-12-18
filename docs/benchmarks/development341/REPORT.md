# WCS copies in the H.E.S.S. Crab spectrum analysis

[Source](https://github.com/BowangLan/rastropy/tree/aa1385e0af92cc499f6073b51138957f1daf09fa) ·
[Eight matched hosts](https://github.com/BowangLan/rastropy/actions/runs/50338529797) ·
[Protocol](METHOD.md) · [Parity checks](PROOF.md)

Each time is a median across hosts. Speedups use within-host pairs with
95% percentile intervals from 10,000 bootstrap samples. Control compares
two runs of original Astropy. An unstable control withholds the speed
claim even when the raw estimate exceeds one. The two estimators include
the energy slices. Both are part of the full tutorial.

## Elapsed

Prior includes region copies. WCS adds the new scope.

### Tutorial seconds

|Task|Stock|Repeat|Prior|WCS|Stock / WCS|Prior / WCS|Control|vs stock|vs prior|
|---|---:|---:|---:|---:|---|---|---|---|---|
| Full tutorial | 110.7075 | 111.2866 | 11.4419 | 11.2410 | 9.944× [9.840, 10.005] | 1.025× [1.018, 1.029] | 0.996× [0.989, 1.008] | Faster | Inconclusive |
| Both estimators | 102.3177 | 102.8183 | 6.7734 | 6.5846 | 15.708× [15.450, 15.903] | 1.038× [1.035, 1.043] | 0.995× [0.989, 1.008] | Faster | Inconclusive |
| Energy slices | 1.7159 | 1.7140 | 1.5167 | 1.4389 | 1.231× [1.156, 1.258] | 1.067× [1.046, 1.082] | 0.999× [0.985, 1.009] | Faster | Faster |

Prior uses frame copies alone. WCS uses WCS copies alone.

### Standalone seconds

|Task|Stock|Repeat|Prior|WCS|Stock / WCS|Prior / WCS|Control|vs stock|vs prior|
|---|---:|---:|---:|---:|---|---|---|---|---|
| 256 copies | 0.0294 | 0.0293 | 0.0197 | 0.0144 | 2.035× [1.991, 2.176] | 1.367× [1.337, 1.383] | 1.001× [0.989, 1.011] | Faster | Faster |
| 2,048 copies | 0.2293 | 0.2270 | 0.1503 | 0.1114 | 2.071× [1.978, 2.245] | 1.353× [1.339, 1.366] | 0.996× [0.987, 1.023] | Faster | Faster |
| 16,384 copies | 1.7999 | 1.7885 | 1.1952 | 0.8869 | 2.107× [1.974, 2.258] | 1.347× [1.330, 1.380] | 1.002× [0.993, 1.023] | Faster | Faster |

## Process CPU

Prior includes region copies. WCS adds the new scope.

### Tutorial seconds

|Task|Stock|Repeat|Prior|WCS|Stock / WCS|Prior / WCS|Control|vs stock|vs prior|
|---|---:|---:|---:|---:|---|---|---|---|---|
| Full tutorial | 110.6818 | 111.2611 | 11.4402 | 11.2361 | 9.946× [9.840, 10.004] | 1.025× [1.018, 1.029] | 0.996× [0.989, 1.008] | Faster | Inconclusive |
| Both estimators | 102.2934 | 102.7958 | 6.7728 | 6.5809 | 15.707× [15.447, 15.901] | 1.038× [1.036, 1.043] | 0.995× [0.989, 1.008] | Faster | Inconclusive |
| Energy slices | 1.7113 | 1.7126 | 1.5166 | 1.4388 | 1.229× [1.153, 1.257] | 1.067× [1.048, 1.082] | 1.001× [0.980, 1.009] | Faster | Faster |

Prior uses frame copies alone. WCS uses WCS copies alone.

### Standalone seconds

|Task|Stock|Repeat|Prior|WCS|Stock / WCS|Prior / WCS|Control|vs stock|vs prior|
|---|---:|---:|---:|---:|---|---|---|---|---|
| 256 copies | 0.0294 | 0.0292 | 0.0197 | 0.0144 | 2.036× [1.991, 2.175] | 1.367× [1.337, 1.383] | 1.001× [0.989, 1.011] | Faster | Faster |
| 2,048 copies | 0.2293 | 0.2270 | 0.1503 | 0.1114 | 2.071× [1.977, 2.245] | 1.353× [1.340, 1.366] | 0.995× [0.987, 1.023] | Faster | Faster |
| 16,384 copies | 1.7998 | 1.7883 | 1.1951 | 0.8868 | 2.107× [1.974, 2.258] | 1.347× [1.330, 1.380] | 1.002× [0.993, 1.023] | Faster | Faster |

## Timed visits by host

Peak resident memory includes tutorial checks and excludes the standalone loop.

|Slot|Host CPU|WCS initializations|Rust copies|Stock MiB|Repeat MiB|Prior MiB|WCS MiB|
|---|---|---:|---:|---:|---:|---:|---:|
| 0 | INTEL(R) XEON(R) PLATINUM 8573C | 4903 | 4499 | 284.4 | 284.7 | 295.7 | 295.2 |
| 1 | AMD EPYC 9V74 80-Core Processor | 4903 | 4499 | 284.6 | 284.7 | 295.6 | 295.7 |
| 2 | AMD EPYC 9V74 80-Core Processor | 4903 | 4499 | 284.5 | 284.4 | 295.8 | 295.4 |
| 3 | INTEL(R) XEON(R) PLATINUM 8573C | 4903 | 4499 | 284.6 | 284.2 | 295.4 | 295.4 |
| 4 | Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz | 4903 | 4499 | 284.7 | 284.2 | 295.8 | 295.9 |
| 5 | Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz | 4903 | 4499 | 284.6 | 284.7 | 295.4 | 295.3 |
| 6 | Intel(R) Xeon(R) 6975P-C | 4903 | 4499 | 284.6 | 284.4 | 295.5 | 295.6 |
| 7 | AMD EPYC 9V74 80-Core Processor | 4903 | 4499 | 284.7 | 284.7 | 296.0 | 295.3 |
