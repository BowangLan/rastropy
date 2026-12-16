# Two-part dates in scheduling and transit predictions

## Questions and evidence

How much time does the full Astroplan tutorial save when short date operations
also use Rust? Does the same implementation help with large arrays of
intervals multiplied by cycle numbers and divided by a scale? Follow the
[Astropy time guide](https://docs.astropy.org/en/stable/time/index.html)
for the public interface. The numerical reference for all jobs is the
[7.2.4 implementation](https://github.com/astropy/astropy/blob/v7.2.4/astropy/time/utils.py).
Use the [locked consumer](../development271/consumer/uv.lock) on CPython
3.12.16 with NumPy 2.5.5, ERFA 2.0.1.5 and Astroplan 0.10.1.

An exploratory trace of the adapted guide with observing acceleration
but original date splitting found 33,933 calls to `day_frac`, including
9,377 scalar additions in scale changes and 5,866 scalar divisions
in `quantity_day_frac`. The trace and local probes have no timing vote.

## Schedule

Replay the original [Astroplan tutorial](https://github.com/astropy/astroplan/blob/17d4909e8e37377b2f1e46153a204230b96367b7/docs/tutorials/scheduling.rst)
with the [offline observer](../../../benchmarks/observing_schedule.py).
The original must stop on step 45 with the recorded `NameError` at line
322. Run it once per configuration without a speed decision. In a separate
job, correct the two names at lines 322 and 398 consistently in all arms.
Include all 84 tutorial steps from mock preparation through the eight
rendered plots, with synchronous scope entry and exit. The
[original methodology](../development271/METHOD.md) specifies the network
substitutes and plot comparison. The new run uses the
[existing worker](../development277/run.py). Require agreement with the
[earlier schedules](../development271/measurements.json) on recorded
science, including transitions, observer caches, tables, constraint
evaluations, plots, warning summary and displayed results. Compare raw
pixels within the run at the same plot position and target order. Record
unmatched orders without assuming their pixels match.

## Kepler

Use the [DR25 signal catalog](https://exoplanetarchive.ipac.caltech.edu/docs/Kepler_KOI_docs.html)
from the NASA Exoplanet Archive. The [catalog paper](https://arxiv.org/abs/1710.06758)
describes the selection. Include every entry, even false positives.
The [column definitions](https://exoplanetarchive.ipac.caltech.edu/docs/API_kepcandidate_columns.html)
specify epoch in BJD minus 2,454,833 days, period in days and duration
in hours. The [example](../../../examples/kepler_windows.py) contains the
exact TAP query and required SHA-256. Interpret epochs on the TDB scale.
Use a fixed four-year interval of 1,460 days. For every integer k with
epoch + period × k in [131, 1591), construct center and contact times.
Half the catalog duration lies on each side of the center. This is a
linear ephemeris model. No timing variations, gaps, observation geometry,
detection thresholds or uncertainty model enter the results.

| Case | Signals | Windows | Time stamps | Calls per timed process |
|---|---:|---:|---:|---:|
| Medium | 64 | 34,564 | 103,692 | 9 |
| Large | 1,024 | 250,798 | 752,394 | 5 |
| Super | 8,054 | 3,959,855 | 11,879,565 | 1 |

Use overlapping prefixes in KOI name order. Start with parsed columns.
Include expansion of the full cycle index, Astropy constructors, hours
conversion, scaling by k, division by two, addition and subtraction.
Exclude imports, network, CSV parsing, serialization and validation.
Record wall and process CPU times for every call, using the median of
each within a worker. Check all iterations and release each output
before starting the next. The RSS high-water mark can include earlier
checks. Report the largest process value by arm.

Check every cycle, signal index and the raw bytes and layout of all six
Julian-date arrays. Compare input digests, type, scale, format, flags,
object fields, warnings and restoration. In the first unscored round
also check exact cycle bounds using rational arithmetic on shortest
round-tripping decimals of parsed fields. Recompute the centered times
using extended precision. Require absolute differences below one
nanosecond for every output. This is a numerical sanity check, distinct
from the byte comparisons against stock. The three cases add no project
votes. The schedule with corrections remains an adaptation.

## Comparisons fixed before publication

Run [one job per case](../../../.github/workflows/day-arithmetic.yml).
Pin each fresh process to one logical CPU with single-threaded numerical
libraries. Two independent stock processes use the original packages.
Build the [previous release code](https://github.com/BowangLan/rastropy/commit/8b875b1b4a591a10d33ee759b6365ff19088027d)
and the measured revision as separate optimized wheels. Both enable
`accelerate_time_scales()`. Both also use `accelerate_observing()` for
the scheduling jobs. Check code, input and binary identities. Only the
unscored first round enables dispatch counters. All four configurations
run once there. In each scored job follow that round with eight complete
rounds using the [balanced scheduler](../development275/schedule.py) with
seed 2752026. No automatic retries. Fail on any changed observation.

Compare median paired wall-time ratios with 95% percentile intervals
from 10,000 resamples of whole rounds with replacement, seed 2822026.
Require the stock/control interval to lie in [0.95, 1.05]. Otherwise
all timing comparisons for that job are inconclusive. With this control,
call a gain for a median above 1.05 and a lower endpoint above 1, or a
regression for a median below 1/1.05 and an upper endpoint below 1.
A 100× result requires a lower endpoint at least 100. These intervals
describe variability within a run on one host.

## Reproduction

From a full checkout of the measured revision, use uv, Rust and a fresh
output directory for each Linux run. Keep ample memory for the full case.
Only public, hash-checked inputs are required.

```sh
study=docs/benchmarks/development282
for task in original adapted medium large super
do
    bash "$study/measure.sh" "$task" "$(mktemp -d)"
done
```
