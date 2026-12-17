# TESS centroid and cutout results

Each ratio is a median of 12 paired wall-time ratios. Brackets show a
95% bootstrap interval. Each time is a median in milliseconds. The
three prepared catalogs overlap and use one detector image. The
tracking jobs include FITS reads, median subtraction, initial peak
selection and measuring positions. The cutout jobs sum the stamps
and collect their bounds. Each job used a separate runner.

| Task | Stock | Scoped | Stock / scoped | Stock / repeat | Decision |
|---|---:|---:|---:|---:|---|
| [1,024 peaks](medium.json) | 54.923 | 0.445 | 123.672× [115.937, 126.732] | 1.002× [0.996, 1.016] | At least 100× |
| [16,384 peaks](large.json) | 489.281 | 5.795 | 84.940× [71.413, 85.425] | 1.000× [0.997, 1.002] | Gain |
| [54,268 peaks](super.json) | 2110.081 | 8.532 | 247.117× [245.808, 247.463] | 1.002× [0.996, 1.004] | At least 100× |
| [One FITS exposure](exposure.json) | 2291.505 | 251.844 | 9.088× [8.817, 9.442] | 0.993× [0.981, 1.004] | Gain |
| [Ten FITS exposures](series.json) | 18165.002 | 795.315 | 22.791× [22.602, 23.065] | 0.997× [0.992, 1.021] | Gain |
| [8,192 Astropy cutouts](astropy.json) | 216.092 | 131.232 | 1.649× [1.634, 1.651] | 0.997× [0.992, 1.005] | Gain |
| [8,192 Photutils cutouts](photutils.json) | 133.195 | 71.835 | 1.858× [1.844, 1.868] | 1.002× [0.995, 1.007] | Gain |

## Independent array comparison

The separate NumPy method groups stamps by clipped dimensions.
It uses integer centers and a fixed 7 × 7 window. It runs last in
each round, so cache and order effects can influence these ratios.

| Prepared catalog | NumPy ms | Scoped ms | NumPy / scoped |
|---|---:|---:|---:|
| 1,024 peaks | 1.565 | 0.445 | 3.517× [3.294, 3.563] |
| 16,384 peaks | 12.226 | 5.795 | 2.102× [1.793, 2.152] |
| 54,268 peaks | 39.109 | 8.532 | 4.595× [4.560, 4.621] |

## Resources and checks

Each job used one logical CPU in a warm process. RSS is the
high-water mark over all methods and validation within a job.

| Task | CPU model | Stock CPU ms | Scoped CPU ms | Peak MiB |
|---|---|---:|---:|---:|
| 1,024 peaks | AMD EPYC 7763 64-Core Processor | 54.921 | 0.447 | 224.9 |
| 16,384 peaks | Intel(R) Xeon(R) 6975P-C | 489.255 | 5.798 | 226.7 |
| 54,268 peaks | AMD EPYC 9V74 80-Core Processor | 2109.928 | 8.538 | 226.2 |
| One FITS exposure | INTEL(R) XEON(R) PLATINUM 8573C | 2291.512 | 251.845 | 249.3 |
| Ten FITS exposures | AMD EPYC 9V74 80-Core Processor | 18162.718 | 795.231 | 263.5 |
| 8,192 Astropy cutouts | AMD EPYC 9V45 96-Core Processor | 216.036 | 131.221 | 226.3 |
| 8,192 Photutils cutouts | AMD EPYC 9V74 80-Core Processor | 133.174 | 71.804 | 225.5 |

All 312 visits matched the output observations of the local
preflight and their own stock reference. Warnings and hook leaks
were absent. The prepared NumPy observations also matched.
The pipeline centroids of the first frame match the full prepared
catalog. Both cutout implementations agree on the bounds and sums.
Native call counts come from the unscored validation visits.

The [timed revision](https://github.com/BowangLan/rastropy/tree/b50feb058d25cb9d673d7dd9271ec47f4a42ceb9)
was built by these [public jobs](https://github.com/BowangLan/rastropy/actions/runs/50075544782).
The subsequent Python adapter accepts additional coordinate layouts.
It was checked separately for output parity. These times apply to the
measured revision only. See [method](METHOD.md), [checksums](pins.json),
[equivalence limits](PROOF.md) and [reproduction steps](README.md).
