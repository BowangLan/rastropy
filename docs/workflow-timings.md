# Astropy and Rastropy across ten projects

[Project selection](workflow-mix.md#selection-and-scoring-rules) ·
[Individual methods](benchmarks.md#astropy-methods-and-rastropy-scopes) ·
[Rebuild these comparisons](../scripts/workflow_charts.py)

Each link opens the corresponding timing report. Both columns use the
same downstream package and inputs within a row. Stock runs the
original packages, including Astropy. Rastropy enables selected Rust
optimizations in Astropy or the downstream package.
Compare within rows because the machines, versions and timing boundaries
vary. The ten projects have equal weight. No survey establishes their
frequency among astronomers.

Times are medians. Speedup is stock elapsed time divided by accelerated
time within each round, then summarized by the median. A value of 2×
means half the time. The control repeats stock in a separate process.
Brackets give 95% bootstrap intervals. The chart uses the single-worker
lensing run and excludes timing for individual steps.

## Project workflows

| Project | Task | Rounds | Stock | Rastropy | Speedup | Stock / repeat |
|---|---|---:|---:|---:|---:|---:|
| [lenstronomy](benchmarks/development298/REPORT.md) | Three-lens cosmology | 10 | 182.19 s | 1.75 s | 104.280× [103.104, 105.081] | 1.000× [0.989, 1.003] |
| [ccdproc](benchmarks/development328/REPORT.md) | Detector calibration | 40 | 81.31 ms | 12.39 ms | 6.565× [6.513, 6.599] | 1.003× [1.003, 1.004] |
| [Gammapy](benchmarks/development351/REPORT.md) | Crab gamma-ray spectrum | 8 | 100.79 s | 9.87 s | 10.213× [9.440, 10.773] | 1.007× [0.996, 1.025] |
| [reproject](benchmarks/development352/REPORT.md) | Eight-tile M17 mosaic | 8 | 13.12 s | 5.87 s | 2.230× [2.222, 2.240] | 1.002× [0.996, 1.007] |
| [Lightkurve](benchmarks/development339/REPORT.md) | Kepler-69 transit search | 8 | 26.44 s | 16.08 s | 1.646× [1.629, 1.656] | 0.999× [0.994, 1.001] |
| [SunPy](benchmarks/development330/REPORT.md) | Solar image reprojection | 8 | 8.28 s | 5.24 s | 1.583× [1.567, 1.600] | 1.013× [0.997, 1.026] |
| [Specutils](benchmarks/development316/REPORT.md) | SDSS equivalent width | 32 | 163.49 ms | 140.98 ms | 1.162× [1.151, 1.171] | 1.020× [1.010, 1.028] |
| [photutils](benchmarks/development296/REPORT.md) | Aperture photometry | 20 | 470.28 ms | 417.56 ms | 1.131× [1.122, 1.136] | 0.998× [0.993, 1.003] |

## Adapted or partial runs

| Project | Task | Rounds | Stock | Rastropy | Speedup | Stock / repeat |
|---|---|---:|---:|---:|---:|---:|
| [Astroplan](benchmarks/development282/REPORT.md) | Corrected schedule | 8 | 10.45 s | 5.33 s | 1.963× [1.933, 1.973] | 0.980× [0.954, 1.009] |
| [spectral-cube](benchmarks/development318/REPORT.md) | H I maps only | 16 | 597.05 ms | 555.66 ms | 1.070× [1.064, 1.081] | 1.008× [1.003, 1.015] |

The original [Astroplan tutorial](benchmarks/development282/SCHEDULE.md)
fails. We timed a corrected version. The [spectral-cube run](benchmarks/development318/README.md)
stops at the H I velocity plot. The separate Herschel comparisons use
a different image from the original ESA selection. Neither row
can earn a 100× vote.

## How to read the uncertainty

The [earlier Specutils report](benchmarks/development268/REPORT.md) had
an unstable stock repeat. The [32-round guide](benchmarks/development316/README.md)
uses the original SDSS input and both plots. Its stock repeat passed.
The ten rows use 10,000 bootstrap resamples of paired rounds. The
stock repeat interval must fit inside 0.95–1.05 to count a gain.

Only the three-lens notebook clears the 100× threshold with a lower
confidence bound above 100. Each project compares selected observations
with the reference. Full object state and equivalence across all inputs
remain unproved. Follow each report for its scope and limitations.

Run `uv run --locked python scripts/workflow_charts.py --check` to
recompute both figures and this table from the archived measurements.
