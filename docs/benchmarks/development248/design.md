# Prespecified comparisons for Parquet catalogs

The primary comparisons are the median of A divided by the median of
D in each job and tier. A direct reader comparison and a changed
workflow answer different questions. A row in this experiment cannot
qualify any of the ten downstream projects. Development profiling and
admission runs preceded timing. Freeze the implementation, worker,
inputs, correctness comparisons and numerical verifier before the
first repeated trial. Keep all trials and perform no automatic retries.

## Workloads

Use the same [IRSA DR24 HATS shard](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/)
as [the earlier study](../development247/REPORT.md). Retain its exact
SHA-256 and first 22,781, 128,610 and 899,259 records. Prefixes overlap.

**Vector read.** The [fixture builder](vectors.py) takes the first
eight visits of every source with at least eight. It keeps raw times,
magnitudes, magnitude errors and flags as four fixed-size list fields
and one scalar ID. There are no quality cuts. Data come from the
survey. The rectangular layout and eight-visit choice are ours. Untimed
preparation uses PyArrow and checks every restored byte. Freeze the
three files by hash. Time a fresh `Table.read(path, format="parquet")`
from the local file through construction of the table.

* A and B use the original Astropy class.
* C selects the original reader on the local Table subclass with
  `use_backend("astropy")`, including entering and exiting the context.
* D uses the local Table subclass with default dispatch.
* S is an independent, untimed plain Astropy subclass. The Astropy
  registry constructs a new instance when coercing to any subclass.
  Compare C and D with S, including the exact lazy attribute sets
  before and after `len`. Compare values, flags, shape, strides,
  metadata, column states and order with A as well. Record and check
  differences in lazy state. Exercise parent relationships, isolation
  and reversible mutation outside the measured interval.

**Variability.** Read the original survey shard on every invocation.
Use the [previous stock recipe](../development247/experiment.py) for
quality filtering. All times, magnitudes and errors must be finite,
errors positive and flags zero. Keep records with 100 or more good
visits. Group by per-band object ID, compute the default Astropy
`sigma_clipped_stats` on each magnitude series, and select objects with
population scatter at least `np.float32(0.10)` mag. Include opening,
decoding, quality selection, aggregation and final selection. The
per-record threshold and variability cut are engineering choices.

* A and B use PyArrow, NumPy, Astropy Table and the stock callback.
* C uses the same expressions and original Table class with
  `accelerate_tables(aggregate=True)` around the table operations.
* D explicitly uses the new `read_lightcurves` and `LightCurves.aggregate`
  APIs, which can summarize before expanding repeated IDs. D must
  produce the same arrays of retained IDs, sizes and magnitudes,
  quality counts, catalog and selected table. It does not return
  intermediate expanded tables. This comparison measures a replacement
  recipe. C measures the effect of scoped acceleration on existing code.

Check the final catalog and selection by byte digests, table and column
fields, units, formats, counts, data types and storage characteristics.
Require the new independent reference to reproduce the previous study's
outputs. Reject any warning. Include all tiers and both tasks even if
a particular comparison fails the speed threshold.

## Admission, timing and analysis

Run stock reference in an independent process without importing Rastropy.
In a second worker check both C and D against it. Count actual native
entries with a profile hook during admission. Check dispatch again
during one warmup per role per tier. Disable both profilers during timing.
Trace actual outputs after each invocation. Require immutable package,
input and configuration checks before and after the run.

Use CPython 3.12.16 with the locked packages, one worker, CPU 2, one
thread per library and a fixed Python hash seed. Use local files with
warm OS caches. Run vectors then variability, each in order of increasing
size. Use 12 complete rounds per size. Rotate ABDC, BCAD, CDBA, DACB
three times. Shift the starting row by the zero-based job and tier
index (three times the job index plus tier index). Each method occurs
three times per position and each ordered adjacent pair three times
within rounds. Exclude setup, imports, garbage collection, integrity
checks and snapshots. Report wall time, process CPU and cumulative
worker peak RSS. Peak RSS cannot isolate one route.

Resample complete rounds jointly 20,000 times with NumPy default_rng
seed 248. Form 95% percentile intervals for ratios of medians. A 100×
pass requires the lower A/D bound to reach 100 and both A/B bounds
inside [0.95, 1.05]. Apply the same rule separately to A/C for the
scoped alternative. A directional finding requires median A/B in
[0.95, 1.05], an interval excluding one and absolute departure from one
larger than both 0.05 and twice the absolute A/B departure. Otherwise
report the direction as inconclusive. Estimates refer to one host
under approximate exchangeability of rounds. They do not account
for all systematic drift or multiple comparisons.

Measure process high-water RSS separately in six fresh interpreters
for the full inputs and roles A, C and D. Include imports and result
checks. Compare their output and dispatch with the same expected
values as the timing trials. Ignore elapsed time in these separate
runs. Treat each as one memory observation per route. The shared
machine may run correctness tests on other cores during admission
and memory checks. Finish those before collecting the timing series.
