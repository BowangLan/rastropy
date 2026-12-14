# Measuring variability across 18.7 million ZTF visits

On the full shard the original Astropy table workflow took **69.35 s**
at the median. Enabling Rastropy reduced that to **4.15 s**, a **16.72×**
speedup (95% paired interval 14.77–19.43×). The grouped MAD call alone
ran **172.11×** faster. It was the only measurement to clear both the
100× and control thresholds. For a job that needs just the selected IDs
and scores, batching light curves by length in Astropy was faster still
at **3.20 s** from the file.

All 96 measured calls and 12 warmups matched the applicable observations.
One independent [time-series cleanup assertion](PROOF.md#exception-cleanup-state)
failed in the full suite. This is a development build with an open
state-parity issue.

[Timings and intervals](METRICS.md) · [Interactive comparison](timings.html) ·
[Contract, proof obligations and gaps](PROOF.md) · [uv replay](REPRODUCE.md) ·
[Machine-readable audit](AUDIT.json)

## Using the new path

For a table of individual observations, compute one robust scatter
estimate per object. The input should contain the object ID and the
measurements to reduce. Astropy applies the callback to every non-key
column.

```python
from astropy.stats import mad_std
from rastropy import accelerate_tables

with accelerate_tables(aggregate=True):
    scatter = visits.group_by("objectid").groups.aggregate(mad_std)
```

Use `median_absolute_deviation` instead to obtain the unscaled statistic.
The scope keeps the original Astropy classes. It temporarily changes method
bindings and restores them on exit. With `from rastropy.table import Table`,
the same expression works without a scope. [A runnable example](../../grouped-statistics.md#robust-scatter)
includes a visit table and dispatch counts.

The new [Rust code](../../../rust/src/grouped.rs) and its
[float32 implementation](../../../rust/src/grouped_f32.rs) compute two
medians in owned memory, one for the center and one for the absolute
deviations. [Python](../../../src/rastropy/table/grouped.py) recognizes
the unmodified callbacks from both packages, handles the scale factor
and preserves Astropy's table construction and fallback behavior.
Ordinary finite float32 and float64 columns can qualify on the pinned
runtime with at least 128 groups of 1–4,096 visits. Precision-specific
bounds and floating-point controls apply. Masks, Quantity columns,
NaNs and arbitrary callbacks retain reference behavior. The optimization
applies to table groups. A direct column-group call still uses Astropy.

## Why this calculation

The [ZTF classification project](https://iopscience.iop.org/article/10.3847/1538-3881/abe853/pdf#page=10)
uses median absolute deviation as a light-curve feature. Here we combine
[Astropy table aggregation](https://docs.astropy.org/en/stable/table/operations.html)
with the [MAD estimate of standard deviation](https://docs.astropy.org/en/stable/api/astropy.stats.mad_std.html).
The numeric reference is Astropy 7.2.4 with NumPy 2.5.5. The linked
online guides describe the interfaces and can change.

An [initial stock profile](raw/pilot.log) recorded 3,960 median calls
and 21,784 column finalizations for 1,980 groups. On a larger pilot
prefix, grouping took 0.077 s and estimating scatter took 2.433 s.
This motivated keeping each column in one native call over all groups.
The pilot included short light curves and used simpler cuts. It has
no role in the speed calculations.

The [ten downstream releases](../development229/releases.json) supply
a separate relevance check. The [source scan](incidence.py) found
five calls spelled `group_by`, three `mad_std` and one
`median_absolute_deviation` across 1,089 Python files. Photutils,
for instance, uses both grouping and MAD in different modules.
The [locations](raw/incidence.json) contain no direct
`.groups.aggregate(...)` chain. Textual names can refer to other
objects, and aliases, notebooks or dynamic dispatch can hide usage.
There is no evidence here that the exact composition is common
in those projects.

## Survey input and checks

The [IRSA ZTF DR24 release](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/)
provides the HATS Parquet data. We used one complete local shard at
Norder 3, Npix 558, and two stored-order prefixes. Reject flagged visits,
nonfinite dates, magnitudes and errors, and nonpositive errors. Keep at
least 26 surviving visits per ID. The [Mon R2 study](https://doi.org/10.3847/1538-3881/ad2fb0)
informed this count criterion. The 0.10 magnitude cutoff on the scaled
scatter is our own benchmark choice. A candidate here is a row passing
the filter. It carries no astrophysical classification.

Of 899,259 object records, **160,049** qualified with 13,148,051 visits
and **84,636** reached the cutoff. An [independent calculation](oracle.py)
used Arrow batches, parent indices and full sorting for each median.
It agreed with a stock-only process on every ID, score and selected row,
including the float32 bytes. The [worker](experiment.py) compares
those results for all calls. It also checks original-class tables,
metadata, group boundaries, key columns, cache fields, storage behavior,
warnings and method restoration for the table implementations. The
[batched alternative](experiment.py) uses Astropy along rows of
equal-length light curves, bypassing the large table. Only its
scientific output and input arrays have corresponding comparisons.

## Interpreting the timings

The [measurement plan](design.md) and [input hashes](raw/plan.sha256)
precede the timed experiment. One process, pinned to a single CPU with
single-thread numerical pools, runs two original Astropy calls, one
scoped call and the batched algorithm in balanced orders. Each input
size uses one warmup per role and eight recorded rounds. Timing excludes
imports, network, verification and forced collection before each call.
The outer test includes local Parquet access, potentially from the page
cache. A smaller prefix can still decode an entire row group.

* **Full file.** The ordinary table path sped up by 3.46×, 16.66× and
  16.72× at the three sizes. The medium result is inconclusive under
  the planned drift rule. The two stock medians had a ratio of 0.926,
  outside 0.95–1.05. The larger two passed the exploratory test.
* **Already filtered visits.** On the full shard the table workflow
  went from 66.97 s to 2.16 s, or 31.06×. File and visit timings include
  the speedup from the existing Rust grouping code as well as the new
  callback. They cannot isolate the contribution of this change.
* **Grouped table already built.** The full-shard callback fell from
  52.41 s to 0.305 s (164.70–179.10×). Its stock/control interval
  was 0.953–1.010. The smaller inputs had median ratios of 138.66×
  and 229.96× but failed the strict control-interval requirement.
* **Changing the algorithm.** For the full file, batched Astropy took
  77.2% of the Rust table time (68.1–89.0%). Starting from packed
  observations, it took 0.813 s. Use this option when the input already
  keeps a source's visits together and intermediate Astropy tables
  are unnecessary. It cannot replace a general grouped-table method.

For 100× from the full file, the entire job would need to finish within
**0.694 s**. Entering the scope, reading, filtering and packing alone
took **1.765 s** at the median. Keeping these observed times fixed
and making all later steps free gives a [conditional upper bound](METRICS.md#how-much-could-faster-table-operations-alone-achieve)
of **39.30×**. Further work on this task needs to address data access
and preparation. This bound depends on the measured serial path.

The [full table](METRICS.md) reports all clocks and identical-code
controls. The intervals resample whole rounds 10,000 times. Eight rounds
on one host offer limited precision. No interval estimates variation
between machines, surveys or user populations. The nested timings,
overlapping prefixes and the two identical stock roles provide no
additional independent workflow votes.

## Evidence for the installed build

* The [wheel](rastropy-0.13.0-cp312-cp312-manylinux_2_38_x86_64.whl)
  and [source distribution](rastropy-0.13.0.tar.gz) are pinned alongside
  [160 source files](source.json) and [179 test files](tests.json).
  A [separate rebuild](raw/rebuild.json) reproduced all 67 installed
  package files including the native binary.
* [192 Rust tests](raw/rust.log), [1,474 focused Python tests](raw/focus.log)
  and [65 selected upstream tests in each mode](raw/upstream.log) passed.
  The [full suite](raw/complete.log) recorded 16,811 passes, 389 passing
  subtests, 11 warnings and the one failure above. The focused tests
  overlap the full run.
* The [verifier and replay tests](raw/verifier.log) passed all 269 cases.
  Recomputing the results from the working journals reproduced the
  [archive](AUDIT.json). The [strict check](raw/strict.log) failed as
  expected. The [measurement-time verifier](raw/measurement-verify.py.txt)
  and [current verifier](verify.py) have identical journal checks.
  The latter also validates the observed failure and control records.

The [proof notes](PROOF.md) identify the earlier test errors and the
reload regression that disabled valid dispatch. Both earlier failures
and the corrected build are retained. The [20 solver checks](raw/proof.json)
cover individual mathematical facts. Bitwise differential tests cover
a finite alphabet exhaustively through length seven, plus samples at
every admitted group length and the complete survey input. Neither
establishes universal equivalence of all floating-point operations,
library calls, metadata interactions or failures.

The [workflow mix](../../workflow-mix.md) still has **0 of 10** projects
qualified at 100× against a target of nine. This standalone survey study
adds no votes. The [103-entry inventory](../../api-inventory.md) still
has 39 guarded native, 29 partial and 35 reference entries. Existing
entries now handle two more callback choices. Neither the inventory
nor the [source survey](../development229/SURVEY.md) estimates the
percentage of astronomers whose workflows would be faster.
