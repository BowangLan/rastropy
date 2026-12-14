# Survey grouping and last observations

The primary comparison runs from opening the survey file through
selection of candidate objects with Astropy and with the table scope.
Three overlapping windows diagnose where the time goes. A second task finds the last usable visit per retained source. The three data sizes
are nested subsets of one [IRSA ZTF DR24 catalog](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/).
No count in this study enters the ten-project panel.

## Input and output

Read shard Npix 558, part 0, in stored order. SHA-256 is
`d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30`.
Use the first 22,781, 128,610 and all 899,259 records. The first two
prefixes end at the 1,024th and 8,192nd light curve with at least
100 visits before quality filtering. These are 404,066, 2,426,783 and
18,700,759 raw visits. Decode entire required row groups for the five
measurement and identifier fields plus the record count field. The
smaller input still pays for decoding its last row group.

Keep finite HMJD, magnitude and positive finite magnitude error, with
zero catalog flags. Retain records with at least 100 surviving visits.
Preserve per-band object IDs, visit order and binary32 photometry.
Use the unmodified `astropy.stats.sigma_clipped_stats` as a callback
on the magnitude column grouped by ID. Select objects with clipped
population standard deviation at least `np.float32(0.10)` mag.
Both numerical cuts are engineering choices. Discovery, error modeling
and the astrophysical meaning of the candidate list are outside scope.

## Roles and clocks

1. A runs the original Astropy table expression.
2. B repeats A in the same process as a negative control.
3. C uses the identical expression with `accelerate_tables(aggregate=True)`.
4. D changes two factors. It uses the same quality cuts on 16,384-record
   PyArrow batches and uses `accelerate_tables(columns=True)`, extracts the group keys,
   aggregates the magnitude column and assembles the same catalog.

Metrics tables label these roles A, A₂, R and C respectively. Equal-length
matrices with `axis=1` are excluded from timing because a preliminary
[full output comparison](../development246/raw/transitions.json) demonstrated different
statistics. The admission and development runs have already taken place.
The following plan is frozen before repeated measurements.

* **File** starts before Parquet open and ends after candidate selection
  and scope exit. It includes decoding, filtering and the Visits, Grouping and Reduction windows.
* **Visits** starts with packed IDs, counts and magnitudes. It includes
  scope entry, expansion to one ID per visit, table construction, grouping,
  reduction, selection and scope exit.
* **Reduction** starts with the grouped table and ends with a catalog.
  D includes key selection and table assembly.
* **Grouping** measures `t.group_by("objectid")` on the constructed table.
* **Latest** begins after File ends. It uses the same prepared table.
  A and B call `astropy.table.unique(t, keys="objectid", keep="last")`.
  C uses `rastropy.table.unique` directly. D calls Astropy's original
  function in `accelerate_tables()`, including context setup and release.
  This measures a separate operation with warm input. It excludes
  reading, filtering and construction. Results include every retained
  object, regardless of its variability classification.

Input observations are strictly increasing in HMJD within each record
on this shard. [An independent check](raw/stress.json) covers all rows.
Thus last in input order also means latest here. The API does no time sort.
The alternate role D tests a changed recipe and cannot identify either
the effect of streaming alone or the effect of column aggregation alone.

Setup, garbage collection, data integrity checks, Python imports,
snapshots and peak memory queries lie outside the timed calls. Read the
local file anew each time with warm OS caches. No network, cold startup or
cold storage claims. Record wall nanoseconds with `perf_counter_ns` and
CPU time for File with `process_time_ns`. Resident memory is
the process high-water mark and cannot identify a per-method peak.

## Admission and design

Run the reference in a separate process with no Rastropy import. Admit
the installed wheel only after both routes reproduce each reference and
report two native plans, one segmented clip and respectively two
and four column gathers across both tasks. Count compiled calls with
a profile hook during admission only. Both dense routines must remain
unused on this input. Compare the original outputs with the
[previous reference](../development246/raw/oracle.json). Independently
index the final retained magnitude in each light curve. Validate all measured
results after timing. Include byte hashes for all three statistics, IDs,
scores, group indices and raw inputs, shapes, dtypes, classes, selected
flags and metadata. Fail on warnings, restoration errors or unexpected
sharing. Check versions, code digests, single-thread settings and affinity.
All full-suite and build activity should finish before starting the timing
worker. CPU 2, one thread per library, hash seed zero. No automatic retries
or deletion of outliers.

Use one warmup per role at each size then eight rounds of all four roles.
Rotate ABDC, BCAD, CDBA, DACB twice, starting one row later at each size.
Every role occurs twice in each position and every ordered adjacent pair
occurs twice within rounds. The worker verifies output for every call.
The 12 warmups have dispatch tracing and never enter the estimates.

Compute ratios of medians. Resample complete rounds jointly 10,000 times
with NumPy default_rng seed 247 and report percentile 2.5 and 97.5.
A comparison passes the 100× screen only if the lower A/C ratio limit
reaches 100 and the A/B interval lies wholly within [0.95, 1.05].
A directional result requires A/B within [0.95, 1.05], the speed interval
excluding 1, and |A/C − 1| greater than both 0.05 and twice |A/B − 1|.
Otherwise report it as inconclusive. Report D separately. The primary
claim concerns the file measurement. A successful component cannot
substitute for a complete job.

These intervals describe eight rounds on one host under an exchangeability
assumption. There is no correction for simultaneous comparisons. The
control probes drift between identical calls and cannot rule out systematic
bias, cache effects, changes in load or correlated service times.

## Memory diagnostic

The [memory script](memory.sh) is independent of timing. Before the
repeated experiment, it runs each operation once in a fresh Linux
process on the full retained table. It compares the reference with
the previous and current wheels on the same typed arrays, requiring
matching input, output and group hashes. It records process peak RSS
before and after the call with output still alive. The peak can include
imports and file-backed pages. The difference between the two peaks
does not measure allocated bytes. No precision or speed claim depends
on this diagnostic.
