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
| [ccdproc](benchmarks/development313/REPORT.md) | Detector calibration | 32 | 90.26 ms | 24.36 ms | 3.707× [3.684, 3.716] | 1.002× [1.001, 1.005] |
| [Gammapy](benchmarks/development317/REPORT.md) | Crab gamma-ray spectrum | 8 | 108.40 s | 20.77 s | 5.201× [5.101, 5.294] | 1.003× [1.000, 1.013] |
| [reproject](benchmarks/development311/REPORT.md) | Eight-tile M17 mosaic | 8 | 10.43 s | 5.55 s | 1.876× [1.870, 1.894] | 1.000× [0.996, 1.008] |
| [Lightkurve](benchmarks/development299/REPORT.md) | Kepler-69 transit search | 8 | 34.09 s | 19.01 s | 1.801× [1.779, 1.807] | 1.001× [0.994, 1.005] |
| [SunPy](benchmarks/development310/REPORT.md) | Solar image reprojection | 8 | 6.25 s | 4.25 s | 1.475× [1.463, 1.486] | 1.000× [0.991, 1.010] |
| [Specutils](benchmarks/development316/REPORT.md) | SDSS equivalent width | 32 | 163.49 ms | 140.98 ms | 1.162× [1.151, 1.171] | 1.020× [1.010, 1.028] |
| [photutils](benchmarks/development296/REPORT.md) | Aperture photometry | 20 | 470.28 ms | 417.56 ms | 1.131× [1.122, 1.136] | 0.998× [0.993, 1.003] |

## Adapted or partial runs

| Project | Task | Rounds | Stock | Rastropy | Speedup | Stock / repeat |
|---|---|---:|---:|---:|---:|---:|
| [Astroplan](benchmarks/development282/REPORT.md) | Corrected schedule | 8 | 10.45 s | 5.33 s | 1.963× [1.933, 1.973] | 0.980× [0.954, 1.009] |
| [spectral-cube](benchmarks/development300/REPORT.md) | H I maps only | 8 | 311.96 ms | 317.63 ms | 0.984× [0.978, 0.994] | 0.998× [0.997, 1.002] |

The original [Astroplan tutorial](benchmarks/development282/SCHEDULE.md)
fails. We timed a corrected version. The [spectral-cube run](benchmarks/development300/README.md)
stops at the H I velocity plot. The separate Herschel comparison used
a different observation and had unstable stock timings. Neither row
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
