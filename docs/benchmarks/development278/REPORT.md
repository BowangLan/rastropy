# Transit search measurements

Measured `aefabb7a1f656be3b12027e471742fc34323db0c` on AMD EPYC 9V74 80-Core Processor, Python 3.12.16.
Each endpoint has eight paired rounds following a separate correctness run.
Times are medians in seconds. Ratios use paired samples, so they can differ
from dividing the displayed medians. Intervals are 95% bootstrap estimates.

| Endpoint | Astropy | Control | Previous | Current | Maximum current RSS MiB |
|---|---:|---:|---:|---:|---:|
| Kepler-69 · Full notebook | 41.15217 | 41.15424 | 23.07059 | 22.40266 | — |
| Kepler-69 · Two search cells | 21.80875 | 21.84996 | 4.42686 | 3.82609 | — |
| ZTF · 1 star | 0.42393 | 0.42415 | 0.01011 | 0.00688 | 145.4 |
| ZTF · 8 stars | 4.17386 | 4.17667 | 0.18147 | 0.09754 | 145.6 |
| ZTF · 32 stars | 15.67191 | 15.69370 | 0.56489 | 0.31092 | 145.6 |

## Stock divided by current

| Endpoint | Median | Interval | Decision |
|---|---:|---:|---|
| Kepler-69 · Full notebook | 1.834× | 1.816–1.841× | Gain |
| Kepler-69 · Two search cells | 5.707× | 5.677–5.733× | Gain |
| ZTF · 1 star | 61.605× | 61.379–61.959× | Gain |
| ZTF · 8 stars | 42.780× | 42.696–43.747× | Gain |
| ZTF · 32 stars | 50.421× | 50.292–50.939× | Gain |

## Previous divided by current

| Endpoint | Median | Interval | Decision |
|---|---:|---:|---|
| Kepler-69 · Full notebook | 1.029× | 1.026–1.034× | Inconclusive |
| Kepler-69 · Two search cells | 1.157× | 1.145–1.171× | Gain |
| ZTF · 1 star | 1.472× | 1.463–1.479× | Gain |
| ZTF · 8 stars | 1.859× | 1.848–1.889× | Gain |
| ZTF · 32 stars | 1.817× | 1.809–1.830× | Gain |

## Stock divided by control

| Endpoint | Median | Interval | Decision |
|---|---:|---:|---|
| Kepler-69 · Full notebook | 0.998× | 0.991–1.002× | Stable |
| Kepler-69 · Two search cells | 0.999× | 0.993–1.002× | Stable |
| ZTF · 1 star | 1.000× | 0.994–1.002× | Stable |
| ZTF · 8 stars | 1.000× | 0.997–1.012× | Stable |
| ZTF · 32 stars | 0.999× | 0.997–0.999× | Stable |

## Observation checks

All measured arms matched their same-host reference for the recorded outputs.
Matching the archived stock outputs from the earlier study is a separate check.

* Kepler output digests differed across studies.
* Medium output digests matched across studies.
* Large output digests matched across studies.
* Super output digests matched across studies.

The earlier Kepler digest matches after changing only the checkout
prefix of 295 FITS filenames. See the [path comparison](paths.json).

## Limit of the two-cell optimization

Removing both search cells entirely would give a median 2.13×
on the stock notebook if all other costs stayed fixed. This hypothetical
limit includes process startup and measurement overhead.

See [the measurement protocol](METHOD.md) for boundaries and limitations.
