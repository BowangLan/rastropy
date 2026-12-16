# First-pass grid measurements

[Method](METHOD.md) · [Interactive results](results.html) · [Parity limits](PROOF.md)

Times are median elapsed seconds over eight balanced rounds on a single
logical CPU. Ratios are paired medians and 95% percentile bootstrap
intervals. The two stock arms run Astropy without importing Rastropy.
Previous uses the original reuse scope and current uses the new
projection scope. Changing detectors disables the cache in both builds.
Only the complete eight-tile mosaic counts as a project.

## Mosaic workflow

| Cut | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---|---|---|---|---|
| [medium](medium.json) | 1.28087 | 1.28104 | 0.79406 | 0.71592 | 1.787× [1.758, 1.798] | 1.107× [1.100, 1.116] | 0.996× [0.992, 1.005] | Faster | Faster |
| [large](large.json) | 2.60657 | 2.61185 | 1.56087 | 1.45505 | 1.789× [1.757, 1.795] | 1.071× [1.048, 1.090] | 1.000× [0.985, 1.000] | Faster | Faster |
| [super](super.json) | 13.38871 | 13.46289 | 7.74515 | 7.47684 | 1.791× [1.781, 1.795] | 1.039× [1.028, 1.042] | 0.994× [0.983, 1.007] | Faster | Inconclusive |

## Changing detectors

| Cut | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---|---|---|---|---|
| [medium](medium.json) | 0.54496 | 0.54165 | 0.53712 | 0.42399 | 1.284× [1.277, 1.297] | 1.267× [1.262, 1.276] | 1.006× [0.995, 1.012] | Faster | Faster |
| [large](large.json) | 2.22952 | 2.23350 | 2.22710 | 1.88656 | 1.181× [1.171, 1.198] | 1.178× [1.172, 1.186] | 0.998× [0.994, 1.011] | Faster | Faster |
| [super](super.json) | 11.39583 | 11.38666 | 11.17931 | 9.40730 | 1.212× [1.209, 1.216] | 1.187× [1.183, 1.196] | 0.999× [0.998, 1.005] | Faster | Faster |

## First mapping

| Cut | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---|---|---|---|---|
| [medium](medium.json) | 0.27324 | 0.27097 | 0.28200 | 0.23316 | 1.168× [1.164, 1.181] | 1.208× [1.201, 1.218] | 1.010× [0.985, 1.019] | Faster | Faster |
| [large](large.json) | 0.56508 | 0.56621 | 0.57389 | 0.50764 | 1.114× [1.113, 1.118] | 1.130× [1.127, 1.138] | 0.999× [0.986, 1.005] | Faster | Faster |
| [super](super.json) | 1.42498 | 1.42948 | 1.49139 | 1.26478 | 1.125× [1.120, 1.138] | 1.174× [1.159, 1.194] | 0.997× [0.990, 1.006] | Faster | Faster |

## Both mapping calls

| Cut | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---|---|---|---|---|
| [medium](medium.json) | 0.54412 | 0.54239 | 0.28790 | 0.23927 | 2.270× [2.259, 2.289] | 1.202× [1.192, 1.212] | 1.009× [0.991, 1.017] | Faster | Faster |
| [large](large.json) | 1.12315 | 1.12371 | 0.58027 | 0.51475 | 2.183× [2.181, 2.226] | 1.126× [1.125, 1.136] | 1.002× [0.993, 1.005] | Faster | Faster |
| [super](super.json) | 2.84742 | 2.85411 | 1.50455 | 1.27802 | 2.221× [2.211, 2.247] | 1.171× [1.157, 1.193] | 0.996× [0.990, 1.005] | Faster | Faster |

## Repeat mapping

| Cut | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---|---|---|---|---|
| [medium](medium.json) | 0.27147 | 0.27093 | 0.00578 | 0.00616 | 43.687× [41.287, 46.394] | 0.937× [0.865, 0.988] | 1.006× [0.994, 1.015] | Faster | Regression |
| [large](large.json) | 0.55737 | 0.55715 | 0.00639 | 0.00681 | 82.418× [76.592, 84.587] | 0.952× [0.868, 0.971] | 1.001× [0.998, 1.026] | Faster | Inconclusive |
| [super](super.json) | 1.42155 | 1.42571 | 0.01332 | 0.01324 | 106.910× [100.171, 110.320] | 0.999× [0.923, 1.058] | 0.996× [0.990, 1.004] | Faster | Inconclusive |

## Memory and machine

Maximum RSS in MiB across all visits, including warmup. The two records
per worker are cumulative high-water marks from startup through the
mosaic observer and through the final detector. An earlier allocation
can set both peaks. Cache payload is separate from RSS.

| Cut | Through | Stock | Control | Previous | Current | CPU |
|---|---|---:|---:|---:|---:|---|
| medium | mosaic | 284.0 | 283.8 | 287.4 | 283.7 | Intel(R) Xeon(R) 6975P-C |
| medium | changing | 311.2 | 311.5 | 316.6 | 283.7 | Intel(R) Xeon(R) 6975P-C |
| large | mosaic | 336.0 | 335.8 | 375.7 | 343.6 | AMD EPYC 9V74 80-Core Processor |
| large | changing | 465.6 | 471.5 | 477.6 | 395.9 | AMD EPYC 9V74 80-Core Processor |
| super | mosaic | 633.4 | 629.8 | 766.9 | 771.1 | AMD EPYC 7763 64-Core Processor |
| super | changing | 920.2 | 918.5 | 993.6 | 838.3 | AMD EPYC 7763 64-Core Processor |
