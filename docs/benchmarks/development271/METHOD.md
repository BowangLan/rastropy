# Scheduling and catalog observation windows

## Selection

Use the [selected Astroplan tutorial](https://github.com/astropy/astroplan/blob/17d4909e8e37377b2f1e46153a204230b96367b7/docs/tutorials/scheduling.rst)
and the [same offline site and name lookups](../development262/METHOD.md).
The original must reproduce the `prior_schedule` failure on line 322.
Only the [two explicitly corrected names](../../../benchmarks/observing_schedule.py)
allow the 84-step variant to run through all four plotting blocks. Check
the failure but do not time it for a performance claim. The adapted
workflow cannot qualify the original project. The [workflow denominator](../../workflow-mix.md)
stays fixed.

The [catalog workload](../../../benchmarks/schedule_grids.py) asks which
ten-minute windows have elevations of at least 30° at start, middle and
end for potential follow-up observations. It uses the first 64, 256 and
1,024 catalog positions from the [SDSS DR7 quasar catalog](https://das.sdss.org/va/qsocat/dr7qso.dat.gz)
([Schneider et al. 2010](https://arxiv.org/abs/1004.1167)). These are
real sky positions, used as fixed ICRS directions. The proposed times
are hypothetical. The cuts overlap and are in file order, with no claim
of being typical or spatially representative.

Use [Observer.altaz](https://astroplan.readthedocs.io/en/latest/api/astroplan.Observer.html#astroplan.Observer.altaz)
at Apache Point Observatory, with the default zero pressure. First
compute 4,320 altitude and azimuth pairs per target, spaced 20 seconds
apart from 2016-07-06 19:00 UTC. Select the earliest maximum altitude
between 02:05 and 07:55 UTC the next day, inclusive. Transform the three
proposed observation instants again, with offsets −300, 0 and +300 s.
Produce the track arrays, selected indices, three-point coordinates and
acceptance mask. The three sample check does not ensure a continuously
clear, dark or conflict-free observing window.

| Tier | Positions | Full track plus window directions |
|---|---:|---:|
| Medium | 64 | 276,672 |
| Large | 256 | 1,106,688 |
| Super | 1,024 | 4,426,752 |

## Comparisons

Stock and control are independent Astropy runs. Previous uses the
[6a82851](https://github.com/BowangLan/rastropy/commit/6a82851f0bce49d49ed534c32e45cfafd01288b6)
observing scope. Scope uses the persistent index. Both use the
original Astroplan imports. The catalog runs process 32 targets at a
time. A fifth arm, batched, uses stock Astropy with up to 128 targets
per group. Keep this alternative even if it is fastest. Only the scope
arms may import Rastropy.

Run one unscored gate process for each arm before timing. Only gates trace
the number of rows entering the observing cache and the original routines
inside it. This includes the one-row calls on complete hits. Calls outside
the cache are excluded from the row counts. Timing workers leave this
instrumentation off. Check the adapter and native file hashes, the worker,
the consumer lock and each input. Check restoration after every invocation.

Check scheduling transitions, score and constraint arrays, displays,
table and observer cache digests, warning summaries, standard output
and plotted curves in every process. For each figure compare raster
bytes only for the same plot position and target order. Keep the raw
orders and digests. Target iteration order can change between stock
runs. Check all catalog array bytes, type, layout, flags, units, clock
components and warning lists. These checks assume SHA-256 collision
resistance. They cannot establish full object graph equivalence or
guarantee every future result.

## Measurement

One independent process per invocation. Use one Linux logical CPU, single
numerical threads and the locked consumer. Exclude interpreter and package
startup, initial IERS loading, network, file validation by the harness and
post-call checks. Use a warm file cache. Include entering and leaving
each scope. For the guide, time execution of the extracted statements
including plots, in-program observers, rendering and score capture.
For the catalog time the read of the compressed file, its digest, numeric
parsing, coordinate and time construction, all transformations, selection
and output assembly. Record the process high-water RSS in KiB including
setup and verification before reading the counter.

Use cyclic rotations of the arm indices 0,1,3,2 or 0,1,4,2,3 and their
reversals. Shuffle the eight or ten whole rounds with Python's random
seed 20261217 plus the case index in the runner. Each arm occupies each
position twice and precedes every other arm twice within rounds. Keep
every run. A pending file, missing worker or observation failure prevents
a verdict for the affected series. Revalidate any earlier completed workers
when continuing.

Divide the stock median by each arm median. Also compare previous divided
by scope. Use NumPy default_rng with seed 20261217 to draw 10,000 paired
bootstrap samples of complete rounds and the 2.5 and 97.5 percentiles.
Require the entire stock/control interval inside [0.95, 1.05] for a
timing verdict. For a gain require a lower endpoint above one and an
improvement above one exceeding both 5% and twice the absolute stock
ratio deviation from one. Require a lower endpoint of at least 100 for a
100× claim. These paired estimates assume exchangeable rounds on this one
machine. There is no population weighting or multiple-testing adjustment.
