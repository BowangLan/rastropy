# Time offsets in observation planning and photon analysis

## Selection and limits

[Astroplan](https://arxiv.org/abs/1712.09631) applies constraints to
observation times. The [scheduling tutorial](https://astroplan.readthedocs.io/en/stable/tutorials/scheduling.html)
is already in the [project mix](../../workflow-mix.md). An exploratory
trace of the corrected tutorial recorded 4,528 time additions, including
3,925 scalar UTC additions of seconds or minutes and 579 involving three
offsets. The earlier implementation required at least 4,096 durations
on an origin in a continuous scale. This suggested a specific opportunity.
Time arithmetic accounts for only part of scheduling. The constraints,
sky transformations, plot generation and intermediate state checks remain.

Use the [same pinned source and two corrections](../../../benchmarks/observing_schedule.py)
and the [earlier observing protocol](../development271/METHOD.md). Run
the original 45-step failure separately and retain the NameError on
line 322. This case has no speed result. The variant runs 84 steps and
has no qualifying weight for the original project. Compare the selected
schedule transitions, table digests, all 1,808 constraint outcomes,
observer caches, scores, displays, warnings, transcript and plot curves
with stock and with [the earlier observations](../development271/measurements.json).
Preserve raw plot hashes and target orders. Require identical rasters
when order and plot index agree. Different target iteration orders can
produce different colors. Full object state, live sites and live sky
name resolution remain outside these checks.

## Independent check on observed events

[Weekly Fermi LAT file 448](https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/photon/lat_photon_weekly_w448_p305_v001.fits)
spans the leap second at the end of 2016. Use its time-system header,
photon times and 107 good-time intervals. The [Fermi documentation](https://fermi.gsfc.nasa.gov/ssc/data/access/lat/lat_data_columns.html)
describes the input fields. The [one-minute window selection](photons.py)
is our application, with no claim that it is a mission analysis standard.

* Use the first 100,000, first 1,000,000 and all 3,776,789 events in file
  order. The three tiers overlap. They produce 300,000, 3,000,000 and
  11,330,367 UTC timestamps. Process 65,536 events per block and keep
  both complete Julian-date components in the result.
* Read the two-part MJD reference in TT, change it to UTC, add mission
  elapsed seconds and calculate the three UTC times at −30, 0 and +30
  SI seconds from each photon. Keep a photon when both endpoints lie
  inside the same good-time interval. Include exact boundary matches.
  Check every product digest, dtype, shape, storage flags and stride
  against Astropy. Require no warnings. All arms use original classes.
* Independently shrink every good-time interval by 30 seconds at
  either end in mission seconds. Use insertion indices into the sorted
  photon times and fill the corresponding slices of a second Boolean
  mask. Require exact agreement. All edges stay in one binary64 binade
  where this integer translation is exact. The interval starts are
  ordered and intervals disjoint. This check verifies the selection.
  It cannot establish absolute clock calibration or correctness of
  every Julian-date bit independently of Astropy.

## Timing rules

Use a single logical CPU, one numerical thread, hash seed zero, UTC,
Agg and the [consumer lock](../development271/consumer/uv.lock).
The [driver](run.py) launches a new interpreter for each arm and case.
Stock and a second stock control do not import Rastropy. Previous and
current use the same release binary. Only the time-scale adapter differs,
using [the previous source](https://github.com/BowangLan/rastropy/blob/98eebc09e7bf9f6fc2ab81c91d65fb8ee8922add/src/rastropy/time/_scales.py)
for previous. Both use `accelerate_time_scales()` and also
`accelerate_observing()` for the tutorial. The previous arm isolates
the operator change. It does not represent a historical wheel build.

Include scope entry and restoration. For the tutorial use the existing
replay clock around the executed statements, including constraint and
schedule observations and Agg rendering. Imports made by the tutorial
are included. Environment preparation, warming the IERS cache, compiling
the documentation, final table and observer-cache inspection are
outside. For photons start before opening the FITS file and finish after
the complete UTC arrays and mask have been assembled. Exclude scientific
validation and product hashes from the photon clock. Record process
peak RSS including preparation and checks. File-system caches can be warm.

Check each arm once with dispatch auditing before scoring. Keep these
records outside timing summaries. For each successful workload use
eight matched rounds in two randomized balanced blocks. Use the
[schedule and seed 2752026](../development275/schedule.py). Resume
only missing workers after an interruption, with the completed prefix
validated. Never delete a result for its speed. Require all four arms,
successful scope restoration and matching observations before reporting.

Compute ratios of medians and percentile intervals from 10,000 paired
whole-round bootstrap samples, seed 2752026. Require the entire 95%
stock/control interval to lie within [0.95, 1.05] before interpreting
either comparison. Count a gain for a ratio above 1.05 with lower limit
above one. Use the reciprocal test for a regression. Require the lower
limit to reach 100 for a 100× result. A small number of rounds, host
load, unadjusted comparisons and overlapping tiers limit generalization.
No timing in this study changes a project vote.

## Independent runs on GitHub

The first [hosted run](https://github.com/BowangLan/rastropy/actions/runs/49681458344)
completed all three Fermi series. All passed the stock control. The
current adapter was slower than the previous adapter at each size.
It repeated the compensated duration calculation once per grid cell.
The follow-up computes each duration pair once per column, in the same
order of floating-point operations, and reuses it for all rows. The
temporary pairs live in the first row of each private output, which is
filled with final results last. No input aliases these outputs. The
[unit tests](../../../rust/src/time_scale.rs) compare every output bit
to an independent call to the scalar operation.

Repeat the three Fermi comparisons under the same protocol, including
the previous adapter on the same new binary. Keep both builds' series
separate. Each comparison is against a simultaneous baseline. Across
different runs, neither a ratio of absolute times nor a change in a
ratio isolates the Rust modification. Retain regressions and failed
controls. The local series has suffered three interruptions with exit
143. Freeze the 64 completed records. Its only complete timed series
is the medium case. Do not pool or extrapolate partial rounds.

All four original tutorial checks passed in the first hosted run. The
adapted stock observation failed the prior-host comparison before any
timed scheduling or adapted candidate work. Keep this failure. The
[diagnostic](diagnose.py) executes each of the four arms once, compares
each to stock on the same runner and separately reports which scientific
or state observations changed from the historical reference. Its
per-process clock is diagnostic only. No scheduling time qualifies.
The strict replay still uses the original historical comparison.
