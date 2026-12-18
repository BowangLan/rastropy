# WStat profiles for the Crab Nebula

[Measured revision](https://github.com/BowangLan/rastropy/tree/8bea81ecf467d1cc47721f5df290b5383cbda3c4) ·
[Eight public jobs](https://github.com/BowangLan/rastropy/actions/runs/50317137177) ·
[Timing boundaries](METHOD.md) · [Correctness limits](PROOF.md)

Stock and Repeat use Gammapy with Astropy. Prior adds the existing
Rastropy scopes including joint fitting. Batched adds `batch=True`.
The 107 statements include both estimators. Their time is the sum of
the original and regrouped measurements within each visit.

Each time is a median. Each ratio is a median of paired ratios with a
95% bootstrap interval. Control compares stock to its repeat. An unstable
control disqualifies speed claims for that row.

## Full tutorial and nested calls

### Elapsed seconds

|Task|Stock|Repeat|Prior|Batched|Stock / batched|Prior / batched|Control|vs stock|vs prior|
|---|---:|---:|---:|---:|---|---|---|---|---|
| Full tutorial | 99.6361 | 101.5027 | 10.8648 | 10.6015 | 9.273× [9.173, 9.518] | 1.028× [1.024, 1.039] | 1.003× [0.998, 1.005] | Faster | Inconclusive |
| Both estimators | 92.1970 | 93.9426 | 6.7025 | 6.4574 | 14.188× [13.944, 14.498] | 1.049× [1.036, 1.062] | 1.002× [0.998, 1.006] | Faster | Inconclusive |
| Original bins | 58.2969 | 59.4938 | 4.1365 | 3.9990 | 14.398× [14.139, 14.744] | 1.041× [1.033, 1.051] | 1.003× [0.998, 1.005] | Faster | Inconclusive |
| Regrouped bins | 33.9001 | 34.4488 | 2.5661 | 2.4584 | 13.889× [13.494, 14.249] | 1.057× [1.041, 1.068] | 1.000× [0.998, 1.007] | Faster | Faster |

### Process CPU seconds

|Task|Stock|Repeat|Prior|Batched|Stock / batched|Prior / batched|Control|vs stock|vs prior|
|---|---:|---:|---:|---:|---|---|---|---|---|
| Full tutorial | 99.6126 | 101.4776 | 10.8580 | 10.5949 | 9.276× [9.175, 9.521] | 1.028× [1.024, 1.039] | 1.003× [0.998, 1.005] | Faster | Inconclusive |
| Both estimators | 92.1747 | 93.9219 | 6.6999 | 6.4517 | 14.190× [13.948, 14.507] | 1.048× [1.037, 1.062] | 1.002× [0.998, 1.006] | Faster | Inconclusive |
| Original bins | 58.2839 | 59.4814 | 4.1355 | 3.9935 | 14.407× [14.136, 14.760] | 1.041× [1.034, 1.051] | 1.003× [0.998, 1.005] | Faster | Inconclusive |
| Regrouped bins | 33.8907 | 34.4405 | 2.5644 | 2.4583 | 13.895× [13.491, 14.247] | 1.058× [1.041, 1.066] | 1.000× [0.998, 1.007] | Faster | Faster |

### Individual jobs

Each link includes four warmups and four timed visits. Times are elapsed
seconds for the full tutorial. Process peak RSS in MiB follows the same
arm order. WStat counts cover individual profile observations in Rust
and Gammapy. A batched total includes four native observations.

| Job | CPU | Stock | Repeat | Prior | Batched | RSS | Native | Reference | Batched totals |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|
| [0](slot0.json) | Intel(R) Xeon(R) 6975P-C | 91.109 | 91.270 | 10.247 | 9.862 | 284.7 / 284.3 / 293.7 / 293.4 | 21940 | 936 | 3042 |
| [1](slot1.json) | AMD EPYC 9V74 80-Core Processor | 99.278 | 103.545 | 10.968 | 10.697 | 284.2 / 284.4 / 293.8 / 293.8 | 21940 | 936 | 3042 |
| [2](slot2.json) | AMD EPYC 7763 64-Core Processor | 153.427 | 149.610 | 15.962 | 15.282 | 284.4 / 284.6 / 293.3 / 293.1 | 22636 | 928 | 3052 |
| [3](slot3.json) | Intel(R) Xeon(R) 6975P-C | 91.194 | 91.080 | 10.210 | 9.843 | 284.6 / 284.3 / 293.2 / 293.5 | 21940 | 936 | 3042 |
| [4](slot4.json) | AMD EPYC 9V45 96-Core Processor | 76.858 | 76.547 | 9.141 | 9.219 | 284.5 / 284.3 / 293.3 / 293.8 | 21940 | 936 | 3042 |
| [5](slot5.json) | INTEL(R) XEON(R) PLATINUM 8573C | 124.897 | 124.825 | 14.007 | 13.616 | 284.8 / 284.2 / 293.2 / 293.7 | 21940 | 936 | 3042 |
| [6](slot6.json) | AMD EPYC 9V74 80-Core Processor | 99.994 | 99.460 | 10.762 | 10.506 | 284.6 / 284.5 / 293.5 / 293.1 | 21940 | 936 | 3042 |
| [7](slot7.json) | AMD EPYC 7763 64-Core Processor | 149.972 | 149.357 | 16.226 | 15.789 | 284.7 / 284.4 / 293.2 / 292.9 | 22636 | 928 | 3052 |

## Scanning 25 normalizations

[Scan revision](https://github.com/BowangLan/rastropy/tree/f930c9ec06c413c7e9187e07c3f5339602b70849) ·
[Three public jobs](https://github.com/BowangLan/rastropy/actions/runs/50318240133) ·
[Input construction and controls](SCALING.md)

Larger sizes repeat the four original observations. Each size uses
eight paired rounds on one host. Prior and Batched both use the shared
covariance and WStat paths. The following process peaks cover all arms.

* [4 spectra](scale-4.json) on Intel(R) Xeon(R) 6975P-C used 259.6 MiB.
* [32 spectra](scale-32.json) on AMD EPYC 9V74 80-Core Processor used 259.7 MiB.
* [256 spectra](scale-256.json) on AMD EPYC 9V45 96-Core Processor used 351.8 MiB.

### Elapsed seconds

|Task|Stock|Repeat|Prior|Batched|Stock / batched|Prior / batched|Control|vs stock|vs prior|
|---|---:|---:|---:|---:|---|---|---|---|---|
| 4 spectra | 0.0987 | 0.0984 | 0.0148 | 0.0126 | 7.890× [7.791, 7.991] | 1.179× [1.154, 1.185] | 1.001× [1.000, 1.004] | Faster | Faster |
| 32 spectra | 0.5002 | 0.4958 | 0.0821 | 0.0726 | 6.955× [6.812, 8.961] | 1.132× [1.116, 1.199] | 1.009× [0.999, 1.296] | Unstable | Unstable |
| 256 spectra | 2.6117 | 2.6146 | 0.4548 | 0.6240 | 4.743× [3.191, 6.525] | 0.839× [0.520, 1.232] | 1.003× [0.993, 1.024] | Faster | Inconclusive |

### Process CPU seconds

|Task|Stock|Repeat|Prior|Batched|Stock / batched|Prior / batched|Control|vs stock|vs prior|
|---|---:|---:|---:|---:|---|---|---|---|---|
| 4 spectra | 0.0986 | 0.0984 | 0.0148 | 0.0126 | 7.890× [7.790, 7.991] | 1.179× [1.154, 1.185] | 1.002× [1.000, 1.004] | Faster | Faster |
| 32 spectra | 0.5001 | 0.4957 | 0.0821 | 0.0726 | 6.954× [6.811, 8.960] | 1.132× [1.116, 1.199] | 1.009× [0.999, 1.296] | Unstable | Unstable |
| 256 spectra | 2.6115 | 2.6144 | 0.4548 | 0.6239 | 4.744× [3.191, 6.525] | 0.839× [0.520, 1.232] | 1.003× [0.993, 1.024] | Faster | Inconclusive |
