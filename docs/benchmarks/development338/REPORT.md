# Region copies in the H.E.S.S. Crab spectrum analysis

[Measured revision](https://github.com/BowangLan/rastropy/tree/ac9a58a940c556db3e96fbe32cff12f6eca15f32) ·
[Eight public jobs](https://github.com/BowangLan/rastropy/actions/runs/50322926086) ·
[Timing boundaries](METHOD.md) · [Correctness limits](PROOF.md)

Stock and Repeat use Gammapy with Astropy. Prior adds the existing
Rastropy scopes including batched WStat. Regions adds
`accelerate_gammapy_regions()`. The 107 statements include both flux
estimators. All 41 energy slices are inside those estimators.

Each time is a median. Each ratio is a median of paired ratios with a
95% bootstrap interval. Control compares stock to its repeat. An unstable
control disqualifies speed claims for that row.

## Full tutorial and nested calls

### Elapsed seconds

|Task|Stock|Repeat|Prior|Regions|Stock / regions|Prior / regions|Control|vs stock|vs prior|
|---|---:|---:|---:|---:|---|---|---|---|---|
| Full tutorial | 103.0019 | 105.3938 | 11.2695 | 10.7337 | 9.471× [9.220, 9.810] | 1.040× [1.025, 1.050] | 0.986× [0.977, 1.001] | Faster | Inconclusive |
| Both estimators | 95.2753 | 97.4275 | 6.9425 | 6.4250 | 14.808× [14.445, 15.310] | 1.065× [1.031, 1.085] | 0.987× [0.977, 1.001] | Faster | Faster |
| Energy slices | 1.6344 | 1.6873 | 2.3346 | 1.4907 | 1.130× [1.068, 1.182] | 1.526× [1.464, 1.549] | 0.982× [0.962, 1.007] | Faster | Faster |

### Process CPU seconds

|Task|Stock|Repeat|Prior|Regions|Stock / regions|Prior / regions|Control|vs stock|vs prior|
|---|---:|---:|---:|---:|---|---|---|---|---|
| Full tutorial | 102.9676 | 105.3636 | 11.2619 | 10.7313 | 9.471× [9.220, 9.810] | 1.040× [1.024, 1.050] | 0.986× [0.977, 1.001] | Faster | Inconclusive |
| Both estimators | 95.2440 | 97.4033 | 6.9366 | 6.4244 | 14.808× [14.443, 15.307] | 1.065× [1.031, 1.085] | 0.987× [0.977, 1.001] | Faster | Faster |
| Energy slices | 1.6274 | 1.6832 | 2.3292 | 1.4906 | 1.127× [1.064, 1.179] | 1.521× [1.464, 1.549] | 0.982× [0.962, 1.005] | Faster | Faster |

### Individual jobs

Each link includes four warmups and four timed visits. Times are elapsed
seconds for the full tutorial. Process peak RSS in MiB follows the same
arm order. The last two columns count the native copies of each region type.

| Job | CPU | Stock | Repeat | Prior | Regions | RSS | Circles | Compounds |
|---|---|---:|---:|---:|---:|---|---:|---:|
| [0](slot0.json) | INTEL(R) XEON(R) PLATINUM 8573C | 122.091 | 122.005 | 13.422 | 12.778 | 284.9 / 284.4 / 293.7 / 295.3 | 953 | 328 |
| [1](slot1.json) | AMD EPYC 9V74 80-Core Processor | 103.868 | 107.421 | 11.344 | 10.588 | 284.6 / 284.5 / 293.8 / 295.6 | 953 | 328 |
| [2](slot2.json) | AMD EPYC 9V45 96-Core Processor | 76.287 | 76.201 | 8.772 | 8.692 | 284.5 / 284.7 / 293.0 / 295.6 | 953 | 328 |
| [3](slot3.json) | Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz | 132.645 | 130.303 | 14.022 | 13.438 | 284.9 / 284.5 / 293.2 / 295.5 | 953 | 328 |
| [4](slot4.json) | AMD EPYC 9V74 80-Core Processor | 102.136 | 103.367 | 11.195 | 10.880 | 284.9 / 284.9 / 293.7 / 295.4 | 953 | 328 |
| [5](slot5.json) | Intel(R) Xeon(R) 6973P-C | 92.256 | 94.407 | 10.251 | 10.006 | 284.4 / 284.8 / 293.1 / 295.6 | 953 | 328 |
| [6](slot6.json) | Intel(R) Xeon(R) 6975P-C | 90.992 | 92.453 | 10.117 | 9.769 | 284.8 / 284.9 / 293.6 / 295.7 | 953 | 328 |
| [7](slot7.json) | AMD EPYC 9V74 80-Core Processor | 134.843 | 137.039 | 14.730 | 14.025 | 284.4 / 284.9 / 293.1 / 295.2 | 953 | 328 |

## Slicing 27 energy bins

[Scan revision](https://github.com/BowangLan/rastropy/tree/ac9a58a940c556db3e96fbe32cff12f6eca15f32) ·
[Three public jobs](https://github.com/BowangLan/rastropy/actions/runs/50322925955) ·
[Input construction and controls](SCALING.md)

Larger sizes repeat the four original observations. Each size uses
six paired rounds on one host. Each scope runs once per sweep. The
process peak includes all three arms and validation.

* [4 spectra](scale-4.json) on AMD EPYC 7763 64-Core Processor used 259.2 MiB.
* [16 spectra](scale-16.json) on INTEL(R) XEON(R) PLATINUM 8573C used 260.4 MiB.
* [64 spectra](scale-64.json) on AMD EPYC 7763 64-Core Processor used 287.7 MiB.

### Elapsed seconds

|Spectra|Stock|Repeat|Regions|Stock / regions|Control|vs stock|
|---|---:|---:|---:|---|---|---|
| 4 | 1.5837 | 1.5651 | 1.0745 | 1.464× [1.377, 1.553] | 1.012× [0.920, 1.090] | Unstable |
| 16 | 4.3781 | 4.3474 | 3.1031 | 1.412× [1.378, 1.428] | 1.007× [0.991, 1.028] | Faster |
| 64 | 26.6169 | 27.1057 | 19.8775 | 1.350× [1.325, 1.385] | 0.985× [0.959, 0.999] | Faster |

### Process CPU seconds

|Spectra|Stock|Repeat|Regions|Stock / regions|Control|vs stock|
|---|---:|---:|---:|---|---|---|
| 4 | 1.5836 | 1.5649 | 1.0745 | 1.464× [1.377, 1.553] | 1.012× [0.920, 1.090] | Unstable |
| 16 | 4.3774 | 4.3443 | 3.1029 | 1.412× [1.378, 1.427] | 1.007× [0.991, 1.027] | Faster |
| 64 | 26.5419 | 27.0284 | 19.8719 | 1.347× [1.320, 1.381] | 0.986× [0.959, 0.999] | Faster |
