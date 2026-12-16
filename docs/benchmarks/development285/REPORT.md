# M17 mosaic and coordinate mapping results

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
| [medium](medium.json) | 1.65572 | 1.65981 | 1.27835 | 1.01192 | 1.641× [1.622, 1.647] | 1.262× [1.255, 1.275] | 0.998× [0.991, 1.006] | Faster | Faster |
| [large](large.json) | 3.31166 | 3.32175 | 2.42035 | 1.94411 | 1.706× [1.699, 1.713] | 1.246× [1.240, 1.255] | 1.001× [0.981, 1.009] | Faster | Faster |
| [super](super.json) | 8.57901 | 8.57023 | 6.18432 | 5.01501 | 1.711× [1.695, 1.749] | 1.240× [1.231, 1.256] | 1.001× [0.999, 1.014] | Faster | Faster |

## First mapping

| Input | Stock | Control | Previous | Current | Stock/current | Previous/current | A/A | vs stock | vs previous |
|---|---:|---:|---:|---:|---|---|---|---|---|
| [medium](medium.json) | 0.34371 | 0.34785 | 0.34740 | 0.35927 | 0.955× [0.946, 0.972] | 0.969× [0.961, 0.977] | 0.988× [0.983, 1.005] | Inconclusive | Inconclusive |
| [large](large.json) | 0.73359 | 0.74035 | 0.69762 | 0.74261 | 0.986× [0.980, 0.995] | 0.940× [0.936, 0.942] | 0.989× [0.973, 1.003] | Inconclusive | Regression |
| [super](super.json) | 0.91346 | 0.89977 | 0.92415 | 0.94015 | 0.969× [0.952, 0.976] | 0.988× [0.965, 1.032] | 1.010× [1.008, 1.022] | Inconclusive | Inconclusive |

## Repeat mapping

| Input | Stock | Control | Previous | Current | Stock/current | Previous/current | A/A | vs stock | vs previous |
|---|---:|---:|---:|---:|---|---|---|---|---|
| [medium](medium.json) | 0.34647 | 0.34748 | 0.11866 | 0.00736 | 47.679× [45.930, 48.701] | 16.164× [15.726, 16.516] | 0.997× [0.994, 1.011] | Faster | Faster |
| [large](large.json) | 0.72280 | 0.72965 | 0.22430 | 0.00724 | 99.733× [90.387, 103.401] | 30.846× [28.147, 32.202] | 0.990× [0.970, 1.004] | Faster | Faster |
| [super](super.json) | 0.89639 | 0.89092 | 0.29588 | 0.01056 | 84.550× [84.029, 93.059] | 28.464× [27.206, 29.306] | 1.018× [0.991, 1.036] | Faster | Faster |

## Both mapping calls

| Input | Stock | Control | Previous | Current | Stock/current | Previous/current | A/A | vs stock | vs previous |
|---|---:|---:|---:|---:|---|---|---|---|---|
| [medium](medium.json) | 0.68905 | 0.69442 | 0.46549 | 0.36642 | 1.880× [1.868, 1.907] | 1.271× [1.266, 1.277] | 0.992× [0.988, 1.008] | Faster | Faster |
| [large](large.json) | 1.45689 | 1.48024 | 0.92246 | 0.75002 | 1.940× [1.932, 1.950] | 1.230× [1.222, 1.236] | 0.985× [0.976, 1.004] | Faster | Faster |
| [super](super.json) | 1.81558 | 1.79028 | 1.21937 | 0.95101 | 1.916× [1.856, 1.936] | 1.293× [1.267, 1.316] | 1.012× [1.003, 1.022] | Faster | Faster |

## Memory during mosaic processing

The first four numbers are maximum process RSS in MiB through the mosaic
observer. Cache peak counts only retained payloads in MiB. Process startup
and verification also contribute to RSS. The tier labels refer to overlapping
subsets of the same M17 field.

| Input | Processor | Stock | Control | Previous | Current | Old cache | New cache |
|---|---|---:|---:|---:|---:|---:|---:|
| medium | Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz | 282.8 | 282.6 | 409.6 | 286.5 | 128.5 | 32.1 |
| large | AMD EPYC 7763 64-Core Processor | 335.7 | 335.9 | 582.9 | 375.2 | 257.0 | 64.3 |
| super | AMD EPYC 9V45 96-Core Processor | 632.7 | 632.2 | 1200.4 | 765.7 | 514.3 | 128.6 |
