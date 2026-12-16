# Transit search results

Every job ran one validation round and eight matched rounds on a single logical CPU.
The jobs used separate runners. Each ratio compares processes on the same runner.

* [Kepler](kepler.json) ran `f98796e50211d567e3ab8478598fbbc24af523b4` on AMD EPYC 7763 64-Core Processor.
* [ZTF](ztf.json) ran `f98796e50211d567e3ab8478598fbbc24af523b4` on AMD EPYC 9V74 80-Core Processor.
* [Holdout](holdout.json) ran `0d744027ad259754af6e5754aba3495a7a150755` on AMD EPYC 9V45 96-Core Processor.

Times are process medians in seconds. RSS is the maximum process high-water
mark in MiB among measured current runs. The notebook observer omits RSS.

| Endpoint | Astropy | Control | Previous | Current | Current RSS |
|---|---:|---:|---:|---:|---:|
| Kepler-69 · Full notebook | 39.67936 | 39.76918 | 22.82402 | 22.55541 | — |
| Kepler-69 · Two search cells | 20.57772 | 20.58686 | 3.76480 | 3.46127 | — |
| ZTF · 1 star | 0.32913 | 0.32966 | 0.00533 | 0.00462 | 146.4 |
| ZTF · 8 stars | 3.25165 | 3.25553 | 0.07530 | 0.05487 | 146.6 |
| ZTF · 32 stars | 12.19590 | 12.18288 | 0.23824 | 0.17651 | 146.6 |
| Short windows · 4 candidates | 0.92164 | 0.93621 | 0.00531 | 0.00510 | 80.4 |
| Short windows · 16 candidates | 3.72872 | 3.74160 | 0.01571 | 0.01437 | 81.1 |
| Short windows · 64 candidates | 15.09742 | 15.18135 | 0.05813 | 0.05261 | 81.1 |

The following intervals use the median of paired ratios and 10,000 bootstrap
samples of whole rounds. Dividing the time medians can yield different values.

## Astropy over current

| Endpoint | Median | 95% interval | Decision |
|---|---:|---:|---|
| Kepler-69 · Full notebook | 1.756× | 1.738–1.772× | Gain |
| Kepler-69 · Two search cells | 5.960× | 5.853–5.963× | Gain |
| ZTF · 1 star | 71.226× | 70.381–71.390× | Gain |
| ZTF · 8 stars | 59.317× | 59.188–59.500× | Gain |
| ZTF · 32 stars | 69.130× | 68.322–69.571× | Gain |
| Short windows · 4 candidates | 180.965× | 167.134–191.691× | At least 100× |
| Short windows · 16 candidates | 258.980× | 256.015–263.077× | At least 100× |
| Short windows · 64 candidates | 288.991× | 281.860–290.752× | At least 100× |

## Previous over current

| Endpoint | Median | 95% interval | Decision |
|---|---:|---:|---|
| Kepler-69 · Full notebook | 1.013× | 1.009–1.018× | Inconclusive |
| Kepler-69 · Two search cells | 1.086× | 1.076–1.097× | Gain |
| ZTF · 1 star | 1.154× | 1.145–1.175× | Gain |
| ZTF · 8 stars | 1.371× | 1.367–1.379× | Gain |
| ZTF · 32 stars | 1.350× | 1.342–1.359× | Gain |
| Short windows · 4 candidates | 1.012× | 0.928–1.112× | Inconclusive |
| Short windows · 16 candidates | 1.092× | 1.075–1.108× | Gain |
| Short windows · 64 candidates | 1.110× | 1.100–1.130× | Gain |

## Stock controls

| Endpoint | Median | 95% interval | Decision |
|---|---:|---:|---|
| Kepler-69 · Full notebook | 0.998× | 0.996–1.001× | Stable |
| Kepler-69 · Two search cells | 1.001× | 0.996–1.004× | Stable |
| ZTF · 1 star | 0.998× | 0.993–1.001× | Stable |
| ZTF · 8 stars | 0.997× | 0.994–1.007× | Stable |
| ZTF · 32 stars | 1.000× | 0.999–1.004× | Stable |
| Short windows · 4 candidates | 0.980× | 0.968–1.012× | Stable |
| Short windows · 16 candidates | 0.997× | 0.989–1.006× | Stable |
| Short windows · 64 candidates | 0.994× | 0.988–0.997× | Stable |

## Survey sizes

Counts of period trials by representation follow from the grid and visit counts.
Reference windows count the C loop iterations before checking window validity.

| Endpoint | Visits | Trials | Bitmap | Sorted | Reference windows |
|---|---:|---:|---:|---:|---:|
| ZTF · 1 star | 77 | 2,048 | 2,048 | 0 | 161,684,475 |
| ZTF · 8 stars | 1,253 | 16,384 | 16,384 | 0 | 1,293,475,800 |
| ZTF · 32 stars | 4,144 | 65,536 | 65,536 | 0 | 5,173,903,200 |
| Short windows · 4 candidates | 307 | 2,048 | 840 | 1,208 | 780,391,520 |
| Short windows · 16 candidates | 1,266 | 8,192 | 3,360 | 4,832 | 3,121,566,080 |
| Short windows · 64 candidates | 5,194 | 32,768 | 13,440 | 19,328 | 12,486,264,320 |

## Whole notebook limit

If all other costs stayed fixed, eliminating both search cells entirely
would yield a median 2.08× on this stock notebook. The full clock
includes interpreter startup and observation overhead.

All four arms agreed on the same-host observations in every recorded round.
See [the protocol](METHOD.md), [candidate selection](HOLDOUT.md) and
[the cross-run reference comparison](PARITY.md).
