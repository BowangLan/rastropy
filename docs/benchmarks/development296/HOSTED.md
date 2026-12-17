# Image display intervals on the second hosted runner

Times are elapsed seconds,
with medians by configuration and paired medians with 95% bootstrap
intervals by comparison. The [protocol](METHOD.md) defines stability,
timing boundaries and sample sizes. For the guide, previous includes
Gaussian rendering. For detector files, previous includes FITS reading.
Current adds display percentiles. The [confirmation](CONFIRMATION.md) does not update the project ledger.
Compare within rows. The execution table gives the revision for each task.

## Complete operations

| Workload | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---|---|---|---|---|
| Photutils guide · hosted | 0.46772 | 0.46731 | 0.40832 | 0.40681 | 1.149× [1.146, 1.153] | 1.004× [1.002, 1.006] | 0.999× [0.997, 1.003] | Faster | Inconclusive |
| VV124 · one exposure | 0.09159 | 0.09217 | 0.09305 | 0.03750 | 2.461× [2.435, 2.610] | 2.478× [2.461, 2.612] | 0.996× [0.982, 1.003] | Faster | Faster |
| Flats and science · 8 frames | 0.69000 | 0.69000 | 0.69646 | 0.29590 | 2.330× [2.325, 2.338] | 2.355× [2.346, 2.361] | 1.000× [0.999, 1.001] | Faster | Faster |
| All 24 detector frames | 2.13088 | 2.12946 | 2.13997 | 0.56177 | 3.785× [3.772, 3.830] | 3.808× [3.793, 3.836] | 1.000× [0.998, 1.002] | Faster | Faster |
| Row correction · 8 frames | 1.02573 | 1.02622 | 0.97515 | 0.63665 | 1.611× [1.608, 1.616] | 1.532× [1.526, 1.535] | 0.999× [0.998, 1.001] | Faster | Faster |
| Full-resolution FITS to PNG | 1.64753 | 1.64793 | 1.64603 | 1.59310 | 1.034× [1.033, 1.035] | 1.033× [1.032, 1.034] | 1.000× [0.998, 1.001] | Inconclusive | Inconclusive |

## Time inside simple_norm

Includes construction of the interval and normalization object for
all frames, measured in the same visits. Excludes reading, applying
the stretch, generating thumbnails and writing the sheet.

| Workload | Stock | Control | Previous | Current | Stock/current | Previous/current | Stock/control | vs stock | vs previous |
|---|---:|---:|---:|---:|---|---|---|---|---|
| VV124 · one exposure | 0.05631 | 0.05641 | 0.05945 | 0.00391 | 14.447× [14.370, 14.457] | 15.187× [15.145, 15.248] | 0.998× [0.978, 1.002] | Faster | Faster |
| Flats and science · 8 frames | 0.40477 | 0.40493 | 0.42254 | 0.03023 | 13.388× [13.358, 13.411] | 13.993× [13.939, 14.031] | 1.000× [0.998, 1.001] | Faster | Faster |
| All 24 detector frames | 1.60895 | 1.60856 | 1.64705 | 0.10050 | 16.004× [15.915, 16.083] | 16.384× [16.278, 16.477] | 1.000× [0.999, 1.001] | Faster | Faster |
| Row correction · 8 frames | 0.65456 | 0.65451 | 0.64543 | 0.30728 | 2.129× [2.128, 2.133] | 2.101× [2.097, 2.102] | 1.000× [0.999, 1.001] | Faster | Faster |

## Process CPU seconds

Median over complete timed visits.

| Workload | Stock | Control | Previous | Current |
|---|---:|---:|---:|---:|
| Photutils guide · hosted | 0.46770 | 0.46708 | 0.40831 | 0.40680 |
| VV124 · one exposure | 0.09160 | 0.09218 | 0.09304 | 0.03750 |
| Flats and science · 8 frames | 0.68983 | 0.68994 | 0.69644 | 0.29589 |
| All 24 detector frames | 2.13009 | 2.12931 | 2.13985 | 0.56175 |
| Row correction · 8 frames | 1.02552 | 1.02585 | 0.97454 | 0.63662 |
| Full-resolution FITS to PNG | 1.64745 | 1.64782 | 1.64592 | 1.59299 |

## Process peak RSS in MiB

One fresh worker per configuration. These figures include interpreter
startup, input checks, imports and the audited operation. Sampling stops
before decoding the generated PNG for validation.

| Workload | Stock | Control | Previous | Current |
|---|---:|---:|---:|---:|
| Photutils guide · hosted | 200.00 | 199.81 | 200.48 | 200.80 |
| VV124 · one exposure | 178.58 | 178.57 | 186.82 | 149.18 |
| Flats and science · 8 frames | 198.08 | 198.04 | 189.06 | 165.67 |
| All 24 detector frames | 200.30 | 199.98 | 191.22 | 167.80 |
| Row correction · 8 frames | 237.09 | 237.24 | 245.99 | 181.62 |
| Full-resolution FITS to PNG | 466.64 | 466.66 | 465.77 | 467.36 |

## Execution and parity

The gate compares every recorded output and requires the expected
native call counts before pairwise timing.

| Workload | CPU model | Rounds | Rust intervals per visit in audit | Revision |
|---|---|---:|---:|---|
| Photutils guide · hosted | AMD EPYC 7763 64-Core Processor | 20 | 1 | [483d7fa6](https://github.com/BowangLan/rastropy/commit/483d7fa674d4a016cf76729af3b3fb05886eac4e) |
| VV124 · one exposure | AMD EPYC 7763 64-Core Processor | 12 | 1 | [483d7fa6](https://github.com/BowangLan/rastropy/commit/483d7fa674d4a016cf76729af3b3fb05886eac4e) |
| Flats and science · 8 frames | AMD EPYC 7763 64-Core Processor | 12 | 8 | [483d7fa6](https://github.com/BowangLan/rastropy/commit/483d7fa674d4a016cf76729af3b3fb05886eac4e) |
| All 24 detector frames | AMD EPYC 7763 64-Core Processor | 12 | 24 | [483d7fa6](https://github.com/BowangLan/rastropy/commit/483d7fa674d4a016cf76729af3b3fb05886eac4e) |
| Row correction · 8 frames | AMD EPYC 7763 64-Core Processor | 12 | 8 | [483d7fa6](https://github.com/BowangLan/rastropy/commit/483d7fa674d4a016cf76729af3b3fb05886eac4e) |
| Full-resolution FITS to PNG | AMD EPYC 7763 64-Core Processor | 12 | 1 | [483d7fa6](https://github.com/BowangLan/rastropy/commit/483d7fa674d4a016cf76729af3b3fb05886eac4e) |
