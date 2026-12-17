# Index construction study

This experiment times an earlier stage than the [event searches](METHOD.md).
It uses a later commit that adds `accelerate_time_order()`, Julian and
Besselian epoch formats, standard datetime, datetime64, FITS and Unix TAI
formats, and support for a separate ordinary column index on the same
table. The previous lookup timings apply to their measured commit only.

Use the same host checks, versions, timing boundaries, shuffled permutations
of three arms, warm-up, 12 paired rounds, seed, thresholds and intervals as
the three-arm experiments in METHOD.md. Use four separately pinned runners.
Each timed visit enters one scope around the following batch. Include the
public constructor and automatic index creation. Keep the final result to
check outside the timer. The inputs have no previous index.

* **sampled** builds 32 TimeSeries from 66,388 Kepler-69 TDB timestamps.
* **binned** builds 32 BinnedTimeSeries from the corresponding nominal bin
  starts and duration arrays described in METHOD.md.
* **million** builds three TimeSeries of 1,048,576 simulated TAI timestamps at 1 ms.
* **shuffled** uses the same synthetic schedule shuffled with seed 3032026.
  Require reference fallback on this negative control.

Report per-constructor time by dividing each visit by its batch size.
Require identical time and bin state, table class, column order, primary key,
sorted date pairs, and row index bytes on the last table in each visit.
Independently check the permutation against unmodified Time.argsort.
Require exact native call counts during warm-up. All arms use Astropy
for copying, index ownership and table creation. Timing excludes input
preparation, verification, downloads and package installation.

```bash
bash docs/benchmarks/development303/construct.sh sampled "$(mktemp -d)"
```
