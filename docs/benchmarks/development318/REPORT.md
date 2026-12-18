# Timing WCSAxes overlays

[First jobs](https://github.com/BowangLan/rastropy/actions/runs/50233337318) ·
[Explicit epochs and image grid](https://github.com/BowangLan/rastropy/actions/runs/50234013655) ·
[Protocol](METHOD.md) · [Grid construction](GRID.md) · [Parity](PROOF.md)

Times are medians in milliseconds. Ratios are medians of paired
within-round ratios with 95% bootstrap intervals. A noisy stock repeat
disqualifies that row. All ratios above one favor the denominator.

## Analysis including all figures

Stock and repeat use the original packages. Prior enables six existing
scopes. Rastropy adds the WCSAxes scope. The two Herschel jobs ran
independently. Compare only within a row.

| Workload | Stock | Repeat | Prior | Rastropy | Stock / Rastropy | Prior / Rastropy | Stock / repeat | vs stock | vs Prior |
|---|---:|---:|---:|---:|---|---|---|---|---|
| H I tutorial | 597.049 | 591.387 | 611.662 | 555.658 | 1.070× [1.064, 1.081] | 1.099× [1.081, 1.105] | 1.008× [1.003, 1.015] | Faster | Faster |
| Herschel · initial | 4,005.217 | 3,986.516 | 4,057.899 | 3,930.526 | 1.018× [1.010, 1.025] | 1.027× [1.022, 1.041] | 1.004× [0.992, 1.009] | Inconclusive | Inconclusive |
| Herschel · revised | 3,042.152 | 3,028.679 | 3,064.854 | 2,851.287 | 1.067× [1.055, 1.080] | 1.075× [1.065, 1.087] | 1.004× [1.001, 1.012] | Faster | Faster |

## H I analysis before final rendering

| Workload | Stock | Repeat | Prior | Rastropy | Stock / Rastropy | Prior / Rastropy | Stock / repeat | vs stock | vs Prior |
|---|---:|---:|---:|---:|---|---|---|---|---|
| H I tutorial | 305.384 | 302.988 | 315.751 | 317.012 | 0.962× [0.955, 0.972] | 0.991× [0.976, 1.002] | 1.009× [0.999, 1.023] | Inconclusive | Inconclusive |
| Herschel · initial | 275.205 | 275.168 | 285.957 | 287.045 | 0.960× [0.949, 0.975] | 0.997× [0.988, 1.002] | 0.997× [0.977, 1.017] | Inconclusive | Inconclusive |
| Herschel · revised | 223.375 | 222.681 | 231.674 | 231.802 | 0.963× [0.950, 0.975] | 0.993× [0.983, 1.009] | 1.001× [0.971, 1.021] | Inconclusive | Inconclusive |

## Final drawing and scope exit

| Workload | Stock | Repeat | Prior | Rastropy | Stock / Rastropy | Prior / Rastropy | Stock / repeat | vs stock | vs Prior |
|---|---:|---:|---:|---:|---|---|---|---|---|
| H I tutorial | 290.834 | 289.034 | 294.662 | 237.991 | 1.216× [1.208, 1.225] | 1.241× [1.229, 1.248] | 1.005× [0.996, 1.010] | Faster | Faster |
| Herschel · initial | 3,053.357 | 3,043.217 | 3,094.991 | 2,974.305 | 1.029× [1.018, 1.032] | 1.034× [1.028, 1.058] | 1.002× [0.995, 1.010] | Inconclusive | Inconclusive |
| Herschel · revised | 2,315.441 | 2,303.812 | 2,331.774 | 2,118.054 | 1.090× [1.082, 1.102] | 1.101× [1.089, 1.115] | 1.004× [0.997, 1.010] | Faster | Faster |

## FK5 to Galactic positions

Stock, repeat and Rastropy process the same batches and concatenate
the transformed pairs. Bulk uses a single stock call with all positions.
The scoped time includes its initial stock call and validation.

### Elapsed milliseconds

| Workload | Stock | Repeat | Bulk | Rastropy | Stock / Rastropy | Bulk / Rastropy | Stock / repeat | vs stock | vs Bulk |
|---|---:|---:|---:|---:|---|---|---|---|---|
| 512 positions | 218.829 | 220.708 | 1.652 | 9.141 | 23.998× [23.703, 24.242] | 0.181× [0.177, 0.186] | 0.993× [0.985, 1.001] | Faster | Slower |
| 48,000 positions | 47.264 | 47.408 | 6.951 | 6.855 | 6.880× [6.818, 7.007] | 1.019× [1.004, 1.049] | 0.999× [0.989, 1.005] | Faster | Inconclusive |
| 65,536 positions | 21.120 | 21.226 | 9.404 | 7.033 | 2.990× [2.942, 3.020] | 1.332× [1.304, 1.353] | 0.995× [0.990, 1.003] | Faster | Faster |
| 1,048,576 positions | 320.878 | 320.124 | 102.777 | 74.913 | 4.275× [4.227, 4.299] | 1.373× [1.366, 1.381] | 1.000× [0.989, 1.006] | Faster | Faster |
| 5,153,387 positions | 1,605.958 | 1,611.891 | 516.700 | 389.900 | 4.121× [4.114, 4.135] | 1.326× [1.323, 1.331] | 0.996× [0.995, 0.997] | Faster | Faster |

### Process CPU milliseconds

| Workload | Stock | Repeat | Bulk | Rastropy | Stock / Rastropy | Bulk / Rastropy | Stock / repeat | vs stock | vs Bulk |
|---|---:|---:|---:|---:|---|---|---|---|---|
| 512 positions | 218.799 | 220.711 | 1.657 | 9.146 | 23.983× [23.686, 24.229] | 0.182× [0.178, 0.187] | 0.993× [0.984, 1.001] | Faster | Slower |
| 48,000 positions | 47.272 | 47.417 | 6.957 | 6.861 | 6.874× [6.814, 7.000] | 1.019× [1.004, 1.048] | 0.999× [0.989, 1.005] | Faster | Inconclusive |
| 65,536 positions | 21.128 | 21.226 | 9.410 | 7.039 | 2.989× [2.940, 3.019] | 1.332× [1.303, 1.352] | 0.995× [0.990, 1.003] | Faster | Faster |
| 1,048,576 positions | 320.795 | 320.102 | 102.781 | 74.915 | 4.277× [4.227, 4.297] | 1.374× [1.366, 1.381] | 1.000× [0.990, 1.006] | Faster | Faster |
| 5,153,387 positions | 1,605.848 | 1,611.806 | 516.715 | 389.883 | 4.121× [4.114, 4.135] | 1.326× [1.323, 1.331] | 0.996× [0.995, 0.997] | Faster | Faster |

## Peak memory and raw records

Maximum process high-water RSS in MiB across timed visits. The grid
workers stay alive across sizes, so their peaks include earlier sizes.

| Records | CPU | Stock | Repeat | Prior or bulk | Rastropy |
|---|---|---:|---:|---:|---:|
| [H I tutorial](tutorial.json) | AMD EPYC 7763 64-Core Processor | 299.7 | 299.6 | 302.7 | 302.9 |
| [Herschel · initial](hhli.json) | INTEL(R) XEON(R) PLATINUM 8573C | 736.3 | 736.1 | 739.6 | 739.5 |
| [Herschel · revised](explicit.json) | AMD EPYC 9V74 80-Core Processor | 736.3 | 736.2 | 739.5 | 739.5 |
| [512 positions](grid.json) | AMD EPYC 9V74 80-Core Processor | 198.8 | 198.8 | 198.8 | 198.8 |
| [48,000 positions](grid.json) | AMD EPYC 9V74 80-Core Processor | 198.8 | 198.8 | 198.8 | 198.8 |
| [65,536 positions](grid.json) | AMD EPYC 9V74 80-Core Processor | 198.8 | 198.8 | 198.8 | 198.8 |
| [1,048,576 positions](grid.json) | AMD EPYC 9V74 80-Core Processor | 198.8 | 198.8 | 247.1 | 198.8 |
| [5,153,387 positions](grid.json) | AMD EPYC 9V74 80-Core Processor | 341.0 | 341.4 | 748.1 | 344.7 |

## Traced overlay calls

| Workload | Initial checks | Other Astropy calls | Rust |
|---|---:|---:|---:|
| H I tutorial | 2 | 0 | 43 |
| Herschel · initial | 2 | 97 | 88 |
| Herschel · revised | 2 | 0 | 185 |
