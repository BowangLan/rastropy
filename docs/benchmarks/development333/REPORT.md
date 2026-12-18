# Four H.E.S.S. spectra in a joint fit

[Measured revision](https://github.com/BowangLan/rastropy/tree/4332bfde715c6d5a60ac89ecdae700ef7081ee0e) ·
[Eight public jobs](https://github.com/BowangLan/rastropy/actions/runs/50298607682) ·
[Timing boundaries](METHOD.md) · [Correctness limits](PROOF.md)

Both stock runs use Gammapy with Astropy. Prior includes the batched
sensitivity, covariance, WStat and flux point scopes. Joint adds
`joint=True`. The full tutorial includes the joint fit. Times are medians.
Ratios use within-host pairs with 95% bootstrap intervals. An unstable
stock repeat disqualifies that comparison.

## Elapsed seconds

|Task|Stock|Repeat|Prior|Joint| Stock / joint | Prior / joint | Control | vs stock | vs prior |
|---|---:|---:|---:|---:|---|---|---|---|---|
| Full tutorial | 109.530 | 111.040 | 13.396 | 12.299 | 8.976× [8.496, 9.353] | 1.102× [1.086, 1.118] | 0.993× [0.980, 1.002] | Faster | Faster |
| Joint fit | 2.365 | 2.425 | 1.446 | 0.392 | 6.360× [5.998, 6.511] | 3.675× [3.611, 3.761] | 1.002× [0.992, 1.028] | Faster | Faster |

## Process CPU seconds

|Task|Stock|Repeat|Prior|Joint| Stock / joint | Prior / joint | Control | vs stock | vs prior |
|---|---:|---:|---:|---:|---|---|---|---|---|
| Full tutorial | 109.509 | 111.015 | 13.387 | 12.290 | 8.977× [8.495, 9.354] | 1.102× [1.086, 1.118] | 0.993× [0.980, 1.002] | Faster | Faster |
| Joint fit | 2.365 | 2.425 | 1.446 | 0.392 | 6.350× [5.997, 6.511] | 3.675× [3.611, 3.761] | 1.001× [0.992, 1.028] | Faster | Faster |

## Individual jobs

Each link includes the four warmups and four timed processes.
Times are elapsed seconds for the complete tutorial. Peak RSS in MiB
follows the same arm order. Counts cover native WStat, shared integrals and covariance updates.

| Job | CPU | Stock | Repeat | Prior | Joint | RSS | WStat | Integral hits | Covariance updates |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|
| [0](slot0.json) | AMD EPYC 9V74 80-Core Processor | 101.153 | 103.226 | 12.404 | 11.732 | 284.4 / 284.3 / 293.3 / 293.4 | 976 | 630 | 741 |
| [1](slot1.json) | INTEL(R) XEON(R) PLATINUM 8573C | 117.906 | 118.853 | 14.388 | 12.865 | 284.4 / 284.6 / 293.1 / 293.3 | 976 | 630 | 741 |
| [2](slot2.json) | AMD EPYC 9V45 96-Core Processor | 77.702 | 81.640 | 10.615 | 9.605 | 284.7 / 284.3 / 293.4 / 293.2 | 976 | 630 | 741 |
| [3](slot3.json) | AMD EPYC 9V45 96-Core Processor | 80.689 | 76.883 | 10.805 | 9.497 | 284.2 / 284.4 / 293.6 / 293.0 | 976 | 630 | 741 |
| [4](slot4.json) | AMD EPYC 7763 64-Core Processor | 148.561 | 148.251 | 17.171 | 15.805 | 285.0 / 284.5 / 293.0 / 292.9 | 976 | 630 | 741 |
| [5](slot5.json) | AMD EPYC 9V74 80-Core Processor | 99.132 | 99.008 | 11.765 | 10.691 | 284.3 / 284.3 / 293.6 / 293.5 | 976 | 630 | 741 |
| [6](slot6.json) | INTEL(R) XEON(R) PLATINUM 8573C | 123.911 | 124.723 | 15.367 | 14.100 | 284.6 / 284.6 / 293.2 / 293.1 | 976 | 630 | 741 |
| [7](slot7.json) | AMD EPYC 7763 64-Core Processor | 147.422 | 149.002 | 17.408 | 15.763 | 284.5 / 284.7 / 293.3 / 293.1 | 976 | 630 | 741 |

## Scanning 13 spectral indices

[Scan revision](https://github.com/BowangLan/rastropy/tree/4057a6fa6af01f1781fef15975ba1574baff3e4b) ·
[Three public jobs](https://github.com/BowangLan/rastropy/actions/runs/50299143258) ·
[Input construction and controls](SCALING.md)

Only the first size uses each real response once. The larger cases
repeat the same four inputs. Each size ran in a separate process with
six paired rounds. Peak RSS covers the entire process.

### Elapsed seconds

| Spectra | Stock | Repeat | Joint | Stock / joint | Control | Decision | Peak MiB |
|---|---:|---:|---:|---|---|---|---:|
| [4](scale-4.json) | 0.2070 | 0.2067 | 0.0473 | 4.366× [4.331, 4.419] | 1.001× [0.983, 1.013] | Faster | 260.2 |
| [32](scale-32.json) | 0.5049 | 0.5018 | 0.1594 | 3.151× [3.142, 3.211] | 1.002× [0.992, 1.023] | Faster | 260.4 |
| [256](scale-256.json) | 2.1408 | 2.2891 | 0.9200 | 2.385× [1.908, 2.908] | 0.938× [0.855, 1.022] | Unstable | 317.2 |

### Process CPU seconds

| Spectra | Stock | Repeat | Joint | Stock / joint | Control | Decision | Peak MiB |
|---|---:|---:|---:|---|---|---|---:|
| [4](scale-4.json) | 0.2070 | 0.2066 | 0.0473 | 4.365× [4.330, 4.420] | 1.001× [0.983, 1.013] | Faster | 260.2 |
| [32](scale-32.json) | 0.5049 | 0.5018 | 0.1594 | 3.150× [3.142, 3.211] | 1.002× [0.992, 1.023] | Faster | 260.4 |
| [256](scale-256.json) | 2.1407 | 2.2889 | 0.9199 | 2.385× [1.908, 2.908] | 0.938× [0.855, 1.022] | Unstable | 317.2 |
