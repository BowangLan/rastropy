# ZTF DR24 from lists and arrays

[Measurement protocol](METHOD.md) · [Parity](PROOF.md) · [Charts](README.md) · [Source](https://github.com/BowangLan/rastropy/tree/b8a66248cfc1ac1c95631922fe92eacd76fb31d9) · [Run 50576513310](https://github.com/BowangLan/rastropy/actions/runs/50576513310)

The first two clocks measure the same job. The SkyCoord clock is inside
the catalog clock. The third measures a separate QTable operation using the
objects that passed the cut. Each row compares the same input and output
on one host. Sizes are nested prefixes of one partition.

Times are marginal medians in milliseconds. Ratios use the median of
paired wall times with a 95% bootstrap interval. A ratio above 1× means
less time. Small differences between a ratio and the quotient of the two
displayed times are expected. A stock repeat interval extending outside
0.95–1.05 withholds both comparisons. No rounds were dropped.

## SkyCoord(ra, dec, unit='deg')

| Rows | Rounds | Astropy | Rastropy | Paired speedup | Decision | Stock / repeat |
|---:|---:|---:|---:|---|---|---|
| 16,384 | 24 | 365.247 | 5.588 | 65.288× [65.044, 65.617] | Faster | 1.018× [1.014, 1.020] |
| 131,072 | 20 | 3,190.754 | 41.339 | 77.129× [77.028, 77.340] | Faster | 0.989× [0.986, 0.994] |
| 899,259 | 16 | 32,280.565 | 487.438 | 66.491× [65.934, 66.891] | Faster | 1.002× [0.996, 1.011] |

## Parquet → 2° search → FITS

| Rows | Rounds | Astropy | Rastropy | Paired speedup | Decision | Stock / repeat |
|---:|---:|---:|---:|---|---|---|
| 16,384 | 24 | 380.301 | 20.724 | 18.359× [18.249, 18.467] | Faster | 1.018× [1.014, 1.021] |
| 131,072 | 20 | 3,253.256 | 105.446 | 30.813× [30.772, 31.052] | Faster | 0.989× [0.986, 0.994] |
| 899,259 | 16 | 32,843.527 | 1,063.630 | 31.050× [30.631, 31.336] | Faster | 1.002× [0.996, 1.010] |

## QTable with angle measurements

| Rows | Rounds | Astropy | Rastropy | Paired speedup | Decision | Stock / repeat |
|---:|---:|---:|---:|---|---|---|
| 12,799 | 24 | 41.655 | 1.477 | 28.213× [27.803, 28.924] | Faster | 1.006× [1.002, 1.011] |
| 41,131 | 20 | 139.919 | 4.048 | 34.578× [34.061, 34.945] | Faster | 0.998× [0.992, 1.007] |
| 420,574 | 16 | 2,583.758 | 52.446 | 49.342× [48.790, 49.520] | Faster | 0.995× [0.988, 0.999] |

## If the input can stay in arrays

Both sides here use unmodified Astropy. The array calls keep the same
float64 precision as the lists. These ratios measure a source change and
give no acceleration credit to Rastropy.

| Operation | Rows | Astropy lists | Astropy arrays | Lists / arrays | Decision |
|---|---:|---:|---:|---|---|
| SkyCoord(ra, dec, unit='deg') | 16,384 | 365.247 | 0.395 | 921.617× [890.716, 938.435] | Faster |
| SkyCoord(ra, dec, unit='deg') | 131,072 | 3,190.754 | 2.463 | 1294.643× [1273.402, 1328.443] | Faster |
| SkyCoord(ra, dec, unit='deg') | 899,259 | 32,280.565 | 4.785 | 6812.901× [6510.592, 7132.365] | Faster |
| Parquet → 2° search → FITS | 16,384 | 380.301 | 9.345 | 40.628× [40.335, 40.876] | Faster |
| Parquet → 2° search → FITS | 131,072 | 3,253.256 | 20.906 | 155.287× [153.750, 156.636] | Faster |
| Parquet → 2° search → FITS | 899,259 | 32,843.527 | 129.952 | 253.086× [251.880, 253.690] | Faster |
| QTable with angle measurements | 12,799 | 41.655 | 0.184 | 226.837× [220.293, 231.298] | Faster |
| QTable with angle measurements | 41,131 | 139.919 | 0.213 | 653.604× [637.906, 665.524] | Faster |
| QTable with angle measurements | 420,574 | 2,583.758 | 0.774 | 3335.152× [3288.144, 3456.892] | Faster |

## Output and resource checks

Every process compared its input positions, selected objects, radius
bytes, FITS file and QTable columns against the stock warm-up. A second
reader and a separate spherical calculation checked membership and
positions by ID and bounded the angular error below 10⁻¹¹ degrees.
The margin is the nearest distance to the 2° cutoff in that calculation.
The FITS hash covers the complete file, including its header.

| Record | Input | Matches | Margin in degrees | FITS bytes | SHA-256 |
|---|---:|---:|---:|---:|---|
| [medium](medium.json) | 16,384 | 12,799 | 0.3296 | 420,480 | `cd374d73660ce183d078a10084281745794410bba702b065e49b85e5ae719993` |
| [large](large.json) | 131,072 | 41,131 | 0.0001487 | 1,327,680 | `9ad82bdd4d5e6cb3fa5c0cd571317f7048d3973c7778c43d0e4fd9947f2d49cc` |
| [super](super.json) | 899,259 | 420,574 | 1.499e-07 | 13,469,760 | `0b9eb5e45e0234d7b6669b3da0cccb899cc271bd6aac268ea1be554bb8e049cf` |

Process high-water marks in MiB include imports, checks and all clocks.

| Size | CPU | Astropy | Repeat | Arrays | Rastropy |
|---|---|---:|---:|---:|---:|
| medium | Intel(R) Xeon(R) 6975P-C | 363.9 | 364.1 | 364.1 | 391.7 |
| large | Intel(R) Xeon(R) 6975P-C | 364.1 | 364.1 | 364.0 | 391.8 |
| super | AMD EPYC 7763 64-Core Processor | 1,372.3 | 1,371.6 | 363.5 | 597.6 |

240 complete catalog jobs, each with one constructor, and 240 separate QTable calls. The three sizes give 9 gains and 0 withheld comparisons among nine rows. None adds a project to the [workflow sample](../../workflow-timings.md).
