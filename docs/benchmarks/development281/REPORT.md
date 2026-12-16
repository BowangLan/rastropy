# Cosmological distance measurements

Measured [a502f2a](https://github.com/BowangLan/rastropy/commit/a502f2a22b5bfbda3292949a73b84b3f7cad1b6a).
Every job used a single logical CPU. All recorded outputs matched
the corresponding Astropy or lenstronomy reference on that host.
The [protocol](METHOD.md) defines the tasks and decision thresholds.

| Task | CPU | Records |
|---|---|---|
| lens | INTEL(R) XEON(R) PLATINUM 8573C | [36 processes](lens.json) |
| desi | AMD EPYC 7763 64-Core Processor | [36 processes](desi.json) |
| sdss | AMD EPYC 9V74 80-Core Processor | [36 processes](sdss.json) |
| all | AMD EPYC 9V45 96-Core Processor | [2 processes](all.json) |

## Paired results

Stock and control are independent reference runs. Previous uses only the
prior accelerators. Current adds the new distance scopes. The 95% intervals
resample complete rounds. Ratios above one favor the denominator.

| Case | Comparison | Median | 95% interval | Decision |
|---|---|---:|---:|---|
| Three lenses · Full notebook | stock / current | 7.485× | 7.363–7.524 | Gain |
| Three lenses · Full notebook | stock / previous | 6.110× | 6.062–6.154 | Gain |
| Three lenses · Full notebook | previous / current | 1.221× | 1.215–1.229 | Gain |
| Three lenses · Full notebook | stock / control | 0.998× | 0.996–1.001 | Stable |
| DESI · 256 models | stock / current | 64.350× | 63.442–66.441 | Gain |
| DESI · 256 models | stock / previous | 35.291× | 34.396–36.569 | Gain |
| DESI · 256 models | previous / current | 1.834× | 1.817–1.867 | Gain |
| DESI · 256 models | stock / control | 1.025× | 0.970–1.027 | Stable |
| DESI · 2,048 models | stock / current | 101.025× | 96.938–103.169 | Gain |
| DESI · 2,048 models | stock / previous | 42.961× | 41.349–44.061 | Gain |
| DESI · 2,048 models | previous / current | 2.347× | 2.325–2.372 | Gain |
| DESI · 2,048 models | stock / control | 1.014× | 0.971–1.031 | Stable |
| DESI · 16,384 models | stock / current | 104.498× | 103.207–108.600 | At least 100× |
| DESI · 16,384 models | stock / previous | 43.342× | 42.785–44.764 | Gain |
| DESI · 16,384 models | previous / current | 2.419× | 2.403–2.429 | Gain |
| DESI · 16,384 models | stock / control | 1.000× | 0.987–1.019 | Stable |
| SDSS · 1,024 quasars | stock / current | 1.795× | 1.782–1.817 | Gain |
| SDSS · 1,024 quasars | stock / previous | 1.077× | 1.057–1.093 | Gain |
| SDSS · 1,024 quasars | previous / current | 1.670× | 1.659–1.686 | Gain |
| SDSS · 1,024 quasars | stock / control | 1.002× | 0.987–1.013 | Stable |
| SDSS · 16,384 quasars | stock / current | 2.199× | 2.183–2.213 | Gain |
| SDSS · 16,384 quasars | stock / previous | 0.999× | 0.989–1.017 | Inconclusive |
| SDSS · 16,384 quasars | previous / current | 2.209× | 2.163–2.238 | Gain |
| SDSS · 16,384 quasars | stock / control | 1.001× | 0.984–1.017 | Stable |
| SDSS · 105,783 quasars | stock / current | 2.200× | 2.172–2.243 | Gain |
| SDSS · 105,783 quasars | stock / previous | 0.988× | 0.983–0.997 | Inconclusive |
| SDSS · 105,783 quasars | previous / current | 2.226× | 2.200–2.250 | Gain |
| SDSS · 105,783 quasars | stock / control | 0.994× | 0.989–1.016 | Stable |

## Process costs

Wall and CPU times are medians in seconds. RSS is the largest process
high water mark in MiB. It includes earlier work in that process.

| Case | Arm | Wall | CPU | RSS |
|---|---|---:|---:|---:|
| Three lenses · Full notebook | stock | 216.239982 | 216.207712 | 341.9 |
| Three lenses · Full notebook | control | 216.701208 | 216.666011 | 341.8 |
| Three lenses · Full notebook | previous | 35.301190 | 35.293200 | 338.1 |
| Three lenses · Full notebook | current | 28.861844 | 28.857085 | 338.0 |
| DESI · 256 models | stock | 2.851872 | 2.851552 | 289.6 |
| DESI · 256 models | control | 2.855357 | 2.855100 | 289.6 |
| DESI · 256 models | previous | 0.080505 | 0.080512 | 289.6 |
| DESI · 256 models | current | 0.043959 | 0.043966 | 289.6 |
| DESI · 2,048 models | stock | 23.183384 | 23.176937 | 289.6 |
| DESI · 2,048 models | control | 22.852998 | 22.842902 | 289.6 |
| DESI · 2,048 models | previous | 0.541300 | 0.541289 | 289.6 |
| DESI · 2,048 models | current | 0.231394 | 0.231389 | 289.6 |
| DESI · 16,384 models | stock | 183.719088 | 183.672699 | 289.6 |
| DESI · 16,384 models | control | 185.033022 | 184.992052 | 289.6 |
| DESI · 16,384 models | previous | 4.227761 | 4.227333 | 289.6 |
| DESI · 16,384 models | current | 1.761509 | 1.761363 | 289.6 |
| SDSS · 1,024 quasars | stock | 0.062772 | 0.062772 | 220.8 |
| SDSS · 1,024 quasars | control | 0.062651 | 0.062658 | 220.9 |
| SDSS · 1,024 quasars | previous | 0.058277 | 0.058277 | 225.7 |
| SDSS · 1,024 quasars | current | 0.034869 | 0.034869 | 225.7 |
| SDSS · 16,384 quasars | stock | 0.708968 | 0.708918 | 220.8 |
| SDSS · 16,384 quasars | control | 0.709009 | 0.708975 | 220.9 |
| SDSS · 16,384 quasars | previous | 0.710071 | 0.710022 | 225.7 |
| SDSS · 16,384 quasars | current | 0.321129 | 0.321097 | 225.7 |
| SDSS · 105,783 quasars | stock | 4.466422 | 4.466020 | 222.4 |
| SDSS · 105,783 quasars | control | 4.456783 | 4.456399 | 220.9 |
| SDSS · 105,783 quasars | previous | 4.513993 | 4.513593 | 225.7 |
| SDSS · 105,783 quasars | current | 2.024884 | 2.024705 | 225.7 |

## Notebook phases

Times are medians in seconds. Individual phase medians need not sum to the total.

| Arm | Scopes and mocks | Sampling | Rendering and exit |
|---|---:|---:|---:|
| stock | 0.0112 | 216.1000 | 0.1293 |
| control | 0.0113 | 216.5602 | 0.1288 |
| previous | 0.0197 | 35.1525 | 0.1291 |
| current | 0.0211 | 28.7121 | 0.1288 |

## Alternative vector calls

Each number is the median of 32 measurements following the corresponding
scalar cases. DESI computes only the three columns. SDSS reuses an
already constructed grid. These measurements have no timing decision.

| Case | Vector time (ms) |
|---|---:|
| DESI · 256 models | 0.0160 |
| DESI · 2,048 models | 0.0211 |
| DESI · 16,384 models | 0.0832 |
| SDSS · 1,024 quasars | 0.2000 |
| SDSS · 16,384 quasars | 2.0590 |
| SDSS · 105,783 quasars | 13.9147 |

[Separate calculations](science.json) agreed on every catalog column,
including the full untimed comparison of all 215,280 DESI samples.
