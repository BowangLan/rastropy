# From a source catalog to barycentric arrival times

## Why this recipe

[Astropy's timing guide](https://docs.astropy.org/en/stable/time/) adds
`light_travel_time` to `t.tdb`. [Susie's timing code](https://susie.readthedocs.io/en/latest/_modules/src/susie/timing_data.html)
also uses these operations. The [public code survey](../development229/SURVEY.md)
found 130 direct `Time` calls across four projects. These sources motivate
the calculation. They give no prevalence estimate for repeated timestamps,
this particular geometry or the chosen sample sizes. Susie itself does
not run in this experiment.

A [diagnostic profile](raw/profile.log) of the original reference on 24,576
real rows with 57 distinct epochs shows time spent in `c2i06a`, `epv00`,
`dtdb` and coordinate object handling. For a fixed site, observations at
exactly the same time can share an observer position. Every row keeps
its own source direction. We expect a benefit when many dates repeat.
Distinct dates may pay for an unsuccessful search.

## Data and interpretation

[Mainzer et al.](https://arxiv.org/abs/1406.6025) describe NEOWISE.
Take [IRSA's Year 1 single-exposure source table](https://irsa.ipac.caltech.edu/cloud_access/#neowise),
order-5 sky partitions 0 then 1, projecting `mjd`, `ra` and `dec`.
Keep the original row order and published labels without resampling.
The three sizes are overlapping prefixes. Read all selected columns
from each touched file before slicing. The first two sizes therefore
pay similar reading costs. [File identities](inputs.json) cover entire
input files, including unused columns.

| Sample | Rows | Different times | Source |
| --- | ---: | ---: | --- |
| Medium | 32,768 | 57 | Prefix of partition 0 |
| Large | 196,608 | 251 | Longer prefix of partition 0 |
| Super | 1,048,576 | 482 | Partition 0 and part of 1 |
| Events | 8,192 | 8,192 | [Fermi week 448](https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/photon/lat_photon_weekly_w448_p305_v001.fits), zero-based rows 2,226,215 to 2,234,406 inclusive |

Use the geocenter as a common test observer and degrees in ICRS for
the individual directions. Interpret NEOWISE labels as UTC.
[IRSA's timing note](https://irsa.ipac.caltech.edu/data/WISE/docs/release/NEOWISE/expsup/sec2_1a.html#mjd)
reports a 1.57 ± 0.25 second difference from the physical midpoint
for these early data. No correction for this difference is applied.
Construct Fermi times from the TT reference split in the EVENTS
header and add [mission elapsed seconds](https://fermi.gsfc.nasa.gov/ssc/data/access/lat/lat_data_columns.html)
with `TimeDelta`. The Fermi sample straddles 2017 January 1.
These calculations test library behavior under a specified geometry.
Scientific spacecraft timing would also require orbit, clock and
observation-specific calibration data.

## Comparisons and timing boundaries

* A and B independently perform the recipe with original Astropy.
* C changes the `Time` import to `rastropy.time`. SkyCoord, EarthLocation
  and TimeDelta retain their stock bindings.
* D retains all original Astropy imports and uses
  `with rastropy.accelerate_time_scales()` around the calculation.
* E is a manual optimization. Use `numpy.unique` on the original
  scalar labels before constructing Time. Transform the compact
  observer through ITRS, GCRS and ICRS with Astropy, expand positions
  before projection, and expand TDB before adding the delay. E uses a
  compact input time object. This changes the program and requires
  knowledge of the frame graph. The follow-up expands its final angles.

The **primary timer** begins before opening local files and ends after
`(t.tdb + t.light_travel_time(pos)).mjd` has been materialized, with
the delay computed first. It includes site, sky position and date
construction, scope entry and exit, Parquet projection and any
concatenation or FITS field conversion. The in-memory window omits
file access. The nested windows are reading, preparation, delay, and
addition through output. E has no phase comparisons for preparation,
delay or addition since it moves work between them.

A separate follow-up timer covers `t.sidereal_time("apparent", "greenwich")`
on the existing instance with the scale caches left by the primary
calculation, including fresh activation and restoration for D. Report
it separately. Each call uses fresh objects. Costs exclude imports,
startup, downloads, validation, garbage collection before trials and
output writes. Expect warm local files.

## Admission

A [separate construction](oracle.py) reads Parquet via a different API
and Fermi by explicit FITS byte offsets. It composes ERFA functions,
IERS offsets, split-day arithmetic and the EPV00 geocenter vector
without the public light-time or coordinate frame transformation
methods. Reference, candidate and oracle share ERFA, some constructors
and arithmetic routines. A separate process runs unmodified Astropy
without importing Rastropy. Then require C, D and E to agree. Every
call checks all three input columns and sixteen float64 array digests,
including both words of source, TT, UT1, TDB, delay and arrival, both
offsets, MJD and apparent angle. E's compact intermediates are restored
to full order outside the timers for validation. Abort on warnings,
mismatched state, missing fields, changed environment or wrong dispatch.

Candidate admission and all measurement warmups profile six native
entry points and check dispatch records. On Fermi the index attempts
must decline, with no observer or sidereal grouping. TT to UTC and
MJD output can still accelerate. All measured calls run without a
profiler. The [auditor](verify.py) reconstructs the schedule without
importing the driver. The premeasurement manifest binds the inputs,
source, evidence, binaries, methods and verifier.

## Analysis

Pin one logical CPU, single numerical threads and a fixed hash seed.
For each case use one warmup per role followed by ten rounds.
A shifted and reversed Williams design balances treatment positions
and adjacent pairs within rounds. Retain 20 warmups and 200 measured
calls. Journal monotonically increasing wall stamps, process CPU time
for the primary window and cumulative peak RSS. An interrupted or
incomplete study yields no conclusion.

For each window report ratios of medians. Resample ten whole paired
rounds with replacement 20,000 times with NumPy seed 254, taking the
2.5th and 97.5th percentiles. A direction requires a stock A/B median
inside [0.95, 1.05], a comparison interval excluding 1 and a median
distance from 1 greater than both 0.05 and twice the A/B distance.
The **100× screen** only applies to A/C and A/D. Require the entire
A/B interval in [0.95, 1.05] and a comparison lower bound at least
100. Report every window, including unstable results. Intervals are
descriptive with no simultaneous coverage guarantee. One host,
overlapping catalogs and a small number of warm rounds limit inference.

The time-series guard's volatile x87 state comparison failed in the
isolated installed-wheel checks. Keep the exact failed test, raw bytes
from separate diagnostics and archived integration outcomes alongside
the timing results. Timing admission requires passing time-specific
checks. It confers no release qualification. No sample contributes a
[whole-project vote](../../workflow-mix.md).
