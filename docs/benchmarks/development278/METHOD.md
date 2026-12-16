# Measuring repeated transit searches

## Scientific question

How much time does a faster [Astropy BoxLeastSquares](https://docs.astropy.org/en/stable/timeseries/bls.html)
save in an actual planet search? The primary endpoint is the full offline
[Lightkurve Kepler-69 tutorial](https://lightkurve.github.io/lightkurve/tutorials/3-science-examples/exoplanets-identifying-transiting-planet-signals.html).
The two cells running period searches are a secondary endpoint. The
[ZTF public survey](https://irsa.ipac.caltech.edu/Missions/ztf.html)
supplies a complementary sparse workload. These are repeated measurements
of existing workloads. Neither the tiers nor the cells create extra votes
in the project-level workflow mix. An example in documentation identifies
a use case but cannot establish its prevalence among astronomers.

## Reproduction

Use Linux x86-64 with Git history, uv, Rust, curl and unzip. Allow space for
the builds and for 36 fresh notebook captures. The commands download
public observations and verify their hashes. Use `ZTF_FILE` to point to
the same local parquet file, and `CPU` to choose a permitted logical CPU.

```sh
study=docs/benchmarks/development278
out=$(mktemp -d)
bash "$study/replay.sh" "$out" build
bash "$study/replay.sh" "$out" ztf
bash "$study/replay.sh" "$out" kepler
```

[The launcher](replay.sh) builds the previous
[e8407e9](https://github.com/BowangLan/rastropy/commit/e8407e978f574c3fec178812c9601558b943ef20)
and current release wheels with the same toolchain. Native Rust sources
outside `bls.rs` must match. An unrelated binary qualification list for
MAD can differ between Python packages. Each measurement uses one CPU
and single-thread settings. [The driver](run.py) checkpoints compact
evidence under `$out/records`. A partial run lacks `complete: true`.
Keep the separate local notebook directory to inspect raw observations.

## What gets timed and checked

* Kepler uses the [pinned notebook](../development215/notebook/exoplanets-identifying-transiting-planet-signals.ipynb)
  and 17 checksummed FITS files from MAST. The query returns the stored
  table. Unplanned requests fail. The process clock includes interpreter
  launch, imports, input checks, scope setup and restoration, all 17 code
  cells, plots, instrumented observation capture, serialization and exit.
  It excludes remote transfer and subsequent comparison. The secondary
  clock sums cells 15 and 32. Both Rust versions enable the same clipping,
  binning and transit hooks. Check each against both controls, including
  code, output, saved arrays, displays and plot bytes. Timings themselves
  are excluded from the scientific comparison. The [checker](../development215/notebook/check_saved.py)
  describes which object state is observed. Hidden state remains open.
* [ZTF DR24](../../../benchmarks/transit_survey.py) uses the first 1, 8
  and 32 qualifying r-band objects in the first 4,096 rows of Npix 558.
  There are 77, 1,253 and 4,144 qualifying visits. Each star uses 2,048
  periods from 1 to 10 days and five durations (5 to 80 minutes). The
  largest tier covers over five billion reference windows. These are
  nested computational scales, not a survey of millions of distinct
  stars. Measure elapsed and CPU time from scope creation through
  magnitude/error conversion, construction, power, selection, mask and
  model to restoration. Exclude process launch, file I/O and comparison.
  Record process peak RSS including imports. Check inputs, warnings,
  units, full periodograms, peak indices, masks, models and dispatch.
  This exercises the search algorithm without claiming a detection.
  The [scientific rationale](../development272/METHOD.md#survey-searches)
  covers the choice of filter, periods and duration grid.

## Decision rule fixed before collecting timings

A stock Astropy process, an independent stock control, the previous
release build and the candidate run once each for correctness before
eight measured rounds. All workers are fresh processes. Every arm
occupies each position twice. Kepler uses [two balanced blocks](../development275/schedule.py)
with seed 2752026. ZTF uses the established cyclic schedule with seed
20261219 plus the tier's star count. Keep every measured round.

Use the median of eight within-round elapsed-time ratios. Report 2.5th
and 97.5th percentiles of 10,000 bootstrap medians resampling intact
rounds with NumPy default_rng seed 2782026. Compare stock/control,
stock/current and previous/current. Score each endpoint only when the
stock/control interval lies entirely within [0.95, 1.05] and all
comparisons pass. A gain requires a median above 1.05 and a lower
limit above 1. A regression requires a median below 1/1.05 and an
upper limit below 1. A 100× claim requires a lower limit at least
100. Otherwise report uncertainty. These small-sample intervals do
not address autocorrelation, multiplicity or generalization across
hosts. Report failed runs and control drift separately. Never combine
rounds from different hosts or substitute a search cell for the whole
tutorial.
