# Time saved on four light-curve analyses

[Research priorities](../research-priorities.md) · [Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/science/compare.html) · [All ten project workflows](../workflow-timings.md)

Both Kepler jobs use observations of Kepler-69. One finds changes in
brightness. The other runs a full Lightkurve transit notebook. The
two ZTF jobs start after data selection. Read the clocks within
each row. These jobs ran on different hosts, each on one logical CPU.

<picture>
  <source media="(max-width: 640px)" srcset="light-curves-mobile.svg">
  <img src="light-curves.svg" alt="Elapsed times, savings and speedups as tabulated.">
</picture>

Elapsed times are medians. For savings, subtract the Rastropy time
from the original time in each round, then take the median. For
speedup, take the median of the ratios within rounds. Rounded medians
can give slightly different arithmetic. Brackets show 95% paired
bootstrap intervals.

| Job | Rounds | Original | Rastropy | Seconds saved | Speedup |
|---|---:|---:|---:|---:|---:|
| [Kepler-69 transit notebook](../benchmarks/development353/kepler.json) | 8 | 32.50 s | 14.16 s | 18.35 [18.18, 18.37] | 2.30× [2.28, 2.31] |
| [ZTF white dwarf candidates](../benchmarks/development355/holdout.json) | 8 | 21.05 s | 57.0 ms | 21.00 [20.81, 21.13] | 368.92× [366.10, 372.79] |
| [Kepler-69 brightness changes](../benchmarks/development294/super.json) | 12 | 17.85 s | 70.5 ms | 17.78 [17.75, 17.82] | 253.08× [244.47, 255.41] |
| [ZTF field 558 transit search](../benchmarks/development355/ztf.json) | 8 | 14.48 s | 137 ms | 14.35 [14.33, 14.36] | 106.05× [104.93, 106.37] |

These are four selected jobs from three studies. The notebook is
the only one of these four that carries a vote in the ten-project
sample. They do not estimate the share of astronomers who benefit.

## What does the ZTF result tell us about eclipse recovery?

[Keller et al. (2022)](https://arxiv.org/abs/2105.14028) ran Astropy’s box least squares
search for 16,916 sources on 32 cores. Their approximately week-long
calculation covered 0.004–0.1 days with uniform frequency spacing.
The 512-period candidate test here runs from 1 to 40 days.
It cannot determine the time needed for the published search, the
number of additional sources that could be searched, or how many
eclipses the extra work might reveal.

The [separate million-period tests](../benchmarks/keller-bls/README.md)
compare Astropy with Rust on two injections and one published binary.
The J1637 result illustrates how two peaks with identical power and
identical selected observations can fall on opposite sides of a
period-recovery tolerance.

## Kepler-69 transit notebook

**Lightkurve with Astropy and Matplotlib** · Lightkurve · 17 cells and 9 plots

Start a fresh process, read the local files, search twice, draw the plots and shut down.
Rastropy accelerates period searches, clipping, binning, unit parsing, FITS access and automatic plot legend placement.

The recorded numeric outputs and 9 plots matched. The checks cover selected observations in 17 cells. Full Python state remains unverified.
Imports, plotting and other work remain. The two searches form only part of this job.

AMD EPYC 9V74 80-Core Processor. The repeated original job took 32.53 s.
The original-to-repeat ratio was 0.999× [0.994, 1.002].

[Method and checks](../../docs/benchmarks/development353/README.md) · [Source](../../docs/benchmarks/development353/METHOD.md) · [Rounds](../../docs/benchmarks/development353/kepler.json) · [Run](https://github.com/BowangLan/rastropy/actions/runs/50396106925)

## ZTF white dwarf candidates

**BoxLeastSquares.power** · 64 objects · 512 periods · 1–40 days

Start with selected ZTF measurements in memory. Build the grid, convert magnitudes to flux, search and return the best periods, masks and fitted models.
Rust checks occupied phase bins in order. Each candidate has 512 trial periods and five durations from 2 to 32 minutes.

All recorded search fields, peak indices, masks, models, input checks and warnings agreed across the four configurations.
Keller et al. searched 0.004–0.1 days. These grids do not overlap. Neither survey completeness nor a speedup for that search follows from these timings.

INTEL(R) XEON(R) PLATINUM 8573C. The repeated original job took 20.93 s.
The original-to-repeat ratio was 1.005× [1.003, 1.009].

[Method and checks](../../docs/benchmarks/development355/PROOF.md) · [Source](../../examples/short_transits.py) · [Rounds](../../docs/benchmarks/development355/holdout.json) · [Run](https://github.com/BowangLan/rastropy/actions/runs/50406119266)

## Kepler-69 brightness changes

**bayesian_blocks with Gaussian errors** · 58,938 points · FITS to ECSV

Read 17 local FITS files, normalize the quarters, fit one light curve and write the changing intervals to ECSV.
Rust skips candidate intervals that cannot win the fit. The combined measurement also accelerates access to FITS columns.

Every visit matched the normalized input arrays, 328 edge values and complete ECSV file bytes. The same job with accelerated fitting and stock file access took 109 ms.
The same star supplied all 17 quarters. A quiet or short series can require very different work. Interpret changes across data gaps with care.

AMD EPYC 9V74 80-Core Processor. The repeated original job took 17.86 s.
The original-to-repeat ratio was 0.999× [0.997, 1.001].

[Method and checks](../../docs/benchmarks/development294/README.md) · [Source](../../examples/kepler_blocks.py) · [Rounds](../../docs/benchmarks/development294/super.json) · [Run](https://github.com/BowangLan/rastropy/actions/runs/49945915578)

## ZTF field 558 transit search

**BoxLeastSquares.power** · 32 stars · 2,048 periods · 1–10 days

Start with selected ZTF measurements in memory. Build the grid, convert magnitudes to flux, search and return the best periods, masks and fitted models.
Rust checks occupied phase bins in order. Each star has 2,048 trial periods and five durations from 5 to 80 minutes.

All recorded search fields, peak indices, masks, models, input checks and warnings agreed across the four configurations.
Reading and selecting the light curves is outside the clock. No independent label was used to score eclipse recovery here.

AMD EPYC 7763 64-Core Processor. The repeated original job took 14.47 s.
The original-to-repeat ratio was 1.001× [1.001, 1.002].

[Method and checks](../../docs/benchmarks/development355/PROOF.md) · [Source](../../benchmarks/transit_survey.py) · [Rounds](../../docs/benchmarks/development355/ztf.json) · [Run](https://github.com/BowangLan/rastropy/actions/runs/50406119266)

## Reconstruction

The [generator](../../scripts/science_charts.py) checks all four
file hashes, excludes only the archived warmups, and checks the
recorded outputs before reconstructing the timed pairs. It repeats
each original resampling scheme with 10,000 draws of whole rounds.
The same draws yield the new intervals for time saved. Each interval
for the original-to-repeat ratio falls inside 0.95–1.05. This check
cannot rule out shared drift or uncertainty across hosts and targets.

From the repository root, run

```sh
uv run --locked --no-sync python -B -m scripts.science_charts --check
uv run --locked --no-sync python -B -m pytest -q tests/test_science_charts.py
```
