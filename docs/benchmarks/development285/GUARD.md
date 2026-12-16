# M17 results after the representation guard

[Confirmation design](REPLAY.md) · [Initial timings](REPORT.md)

## M17 mosaic and coordinate mapping results

[Design](METHOD.md) · [Interactive comparison](results.html) · [Correctness](PROOF.md)

Median wall times in seconds. Ratios use the median of eight within-round
ratios, with 95% bootstrap intervals. A/A compares the two independent stock
processes. An unstable A/A interval overrides the speed verdicts.
Only the eight-tile mosaic runs the full selected Reproject guide. The
mapping diagnostic uses the entire corresponding output grid and the
first detector. A fresh scope separates it from the mosaics.

## Mosaic workflow

| Input | Stock | Control | Previous | Current | Stock/current | Previous/current | A/A | vs stock | vs previous |
|---|---:|---:|---:|---:|---|---|---|---|---|
| [medium](guard-medium.json) | 1.25973 | 1.25353 | 0.99982 | 0.77424 | 1.636× [1.616, 1.644] | 1.285× [1.268, 1.302] | 1.004× [0.997, 1.010] | Faster | Faster |
| [large](guard-large.json) | 1.92161 | 1.90925 | 1.40367 | 1.14954 | 1.661× [1.645, 1.684] | 1.221× [1.201, 1.266] | 0.999× [0.998, 1.007] | Faster | Faster |
| [super](guard-super.json) | 13.18276 | 13.15737 | 9.41855 | 7.57451 | 1.737× [1.713, 1.747] | 1.241× [1.225, 1.249] | 1.003× [0.998, 1.006] | Faster | Faster |

## First mapping

| Input | Stock | Control | Previous | Current | Stock/current | Previous/current | A/A | vs stock | vs previous |
|---|---:|---:|---:|---:|---|---|---|---|---|
| [medium](guard-medium.json) | 0.26491 | 0.26510 | 0.26335 | 0.27539 | 0.961× [0.958, 0.977] | 0.959× [0.933, 0.962] | 0.993× [0.987, 1.013] | Inconclusive | Inconclusive |
| [large](guard-large.json) | 0.42773 | 0.42796 | 0.39382 | 0.43487 | 0.983× [0.925, 0.986] | 0.904× [0.856, 0.913] | 0.998× [0.993, 1.002] | Inconclusive | Regression |
| [super](guard-super.json) | 1.41174 | 1.41177 | 1.47388 | 1.47405 | 0.960× [0.946, 0.962] | 0.999× [0.993, 1.007] | 1.001× [0.984, 1.006] | Inconclusive | Inconclusive |

## Repeat mapping

| Input | Stock | Control | Previous | Current | Stock/current | Previous/current | A/A | vs stock | vs previous |
|---|---:|---:|---:|---:|---|---|---|---|---|
| [medium](guard-medium.json) | 0.26452 | 0.26498 | 0.09396 | 0.00534 | 50.618× [46.552, 52.241] | 17.547× [16.584, 18.339] | 1.008× [0.998, 1.011] | Faster | Faster |
| [large](guard-large.json) | 0.41989 | 0.42039 | 0.13509 | 0.00553 | 75.955× [71.464, 79.344] | 24.489× [23.058, 25.531] | 0.998× [0.992, 1.000] | Faster | Faster |
| [super](guard-super.json) | 1.40465 | 1.40765 | 0.43424 | 0.01254 | 111.745× [110.913, 114.874] | 34.906× [34.467, 36.474] | 0.999× [0.994, 1.004] | Faster | Faster |

## Both mapping calls

| Input | Stock | Control | Previous | Current | Stock/current | Previous/current | A/A | vs stock | vs previous |
|---|---:|---:|---:|---:|---|---|---|---|---|
| [medium](guard-medium.json) | 0.52944 | 0.53090 | 0.35800 | 0.28103 | 1.892× [1.887, 1.917] | 1.277× [1.246, 1.281] | 1.000× [0.992, 1.012] | Faster | Faster |
| [large](guard-large.json) | 0.84741 | 0.85001 | 0.52905 | 0.44057 | 1.926× [1.812, 1.929] | 1.198× [1.137, 1.210] | 0.997× [0.996, 1.001] | Faster | Faster |
| [super](guard-super.json) | 2.81533 | 2.82110 | 1.90767 | 1.48625 | 1.899× [1.874, 1.901] | 1.282× [1.274, 1.296] | 1.000× [0.986, 1.005] | Faster | Faster |

## Memory during mosaic processing

The first four numbers are maximum process RSS in MiB through the mosaic
observer. Cache peak counts only retained payloads in MiB. Process startup
and verification also contribute to RSS. The tier labels refer to overlapping
subsets of the same M17 field.

| Input | Processor | Stock | Control | Previous | Current | Old cache | New cache |
|---|---|---:|---:|---:|---:|---:|---:|
| medium | Intel(R) Xeon(R) 6975P-C | 284.1 | 280.2 | 411.3 | 287.8 | 128.5 | 32.1 |
| large | AMD EPYC 9V45 96-Core Processor | 336.8 | 336.3 | 584.3 | 376.3 | 257.0 | 64.3 |
| super | AMD EPYC 7763 64-Core Processor | 633.2 | 633.0 | 1185.0 | 766.4 | 514.3 | 128.6 |
