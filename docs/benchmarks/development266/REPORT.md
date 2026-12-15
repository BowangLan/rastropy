# Gaussian models and aperture photometry

Times are medians in milliseconds. A/A divides the two stock Astropy medians.
The ratio divides the first by the accelerated median. The interval resamples
seven paired rounds. Peak process RSS in MiB is shown as stock / accelerated.
See [method and scope](README.md) and [individual rounds](measurements.json).

| Case | Tier | Pixels | Stock | Scope | A/A | Ratio | 95% CI | Peak RSS | Verdict |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| `photutils_aperture` | medium | 150,000 | 956.96 | 823.78 | 0.909 | 1.16× | 1.02–1.24 | 196.2 / 196.5 | inconclusive |
| `gaussian_grid` | medium | 131,072 | 3.65 | 3.17 | 1.025 | 1.15× | 1.02–1.38 | 121.7 / 118.5 | faster |
| `gaussian_catalog` | medium | 131,072 | 533.59 | 2.74 | 1.058 | 194.65× | 163.82–281.65 | 128.9 / 128.9 | inconclusive |
| `gaussian_grid` | large | 1,179,648 | 164.86 | 48.89 | 0.975 | 3.37× | 2.83–4.14 | 177.7 / 150.6 | faster |
| `gaussian_catalog` | large | 1,179,648 | 4702.54 | 19.17 | 1.004 | 245.28× | 192.91–292.76 | 128.9 / 128.9 | faster |
| `gaussian_grid` | super | 10,616,832 | 2260.12 | 443.71 | 1.058 | 5.09× | 3.61–6.13 | 682.2 / 438.8 | inconclusive |
| `gaussian_catalog` | super | 10,616,832 | 63566.92 | 574.22 | 1.014 | 110.70× | 103.75–148.72 | 162.5 / 247.9 | faster |
