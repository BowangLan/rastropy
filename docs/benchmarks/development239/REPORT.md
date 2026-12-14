# Stacking event tables with mixed byte orders

On **3,776,789 Fermi photons** the prepared Gammapy stack took
**396.5 ms in Astropy and 69.7 ms in Rastropy** in the lower contention
repeat. The 5.69× estimate applies only to this step. From opening
the FITS file through energy selection, the ratio was 1.08× and the
interval included one. No complete project qualifies at 100×.

| Full Fermi input | Astropy median | Rastropy median | Ratio | Paired 95% interval | Exploratory outcome |
|---|---:|---:|---:|---:|---|
| Five numeric columns | 65.2 ms | 40.4 ms | 1.62× | 1.01–1.99× | Faster |
| Time column | 374.4 ms | 24.3 ms | 15.44× | 11.68–23.02× | Inconclusive control |
| Gammapy stack | 396.5 ms | 69.7 ms | 5.69× | 5.48–6.81× | Faster |
| FITS through energy selection | 3.013 s | 2.780 s | 1.08× | 0.94–1.20× | Inconclusive |

The numeric case met the exploratory rule in the repeat. Its lower
bound of 1.01× is close to equality. The original batch and direct
wheel comparison were inconclusive. The complete test suite has an
[unresolved time-series state failure](PROOF.md#open-failure-in-the-time-series-guard).

Four of the 15 cases in the lower contention repeat met the exploratory
improvement rule. These were the million-row Time column, the full
numeric and Gammapy stacks and 8,192 ZTF light curves. Eleven were
inconclusive. No case passed the 100× screen. No stock control interval
lay entirely inside ±5%, so even the positive findings need independent
replication.

[All medians, ratios and paired intervals](METRICS.md) ·
[Explore the trials](timings.html) ·
[Verification record](AUDIT.json) ·
[Usage](../../stacking.md) ·
[Proof limits](PROOF.md) ·
[Reproduce with uv](REPRODUCE.md)

## Which calls this covers

The [Astropy table guide](https://docs.astropy.org/en/stable/table/operations.html)
describes vertical stacking. The online documentation consulted is
for 8.0.3. The reference here is the installed Astropy 7.2.4.
The [public source scan](../development229/SURVEY.md) found 19 direct
calls to `table.vstack` in four projects. We used the
[Gammapy 2.2 event list code](https://github.com/gammapy/gammapy/blob/v2.2/gammapy/data/event_list.py#L164-L196)
for both combining a list and updating it one observation at a time.

The [previous implementation](../development238/REPORT.md) copied
the packed data when inserting a numeric column. The new
[Rust function](../../../rust/src/stack.rs) allocates a typed,
NumPy-owned result and fills it through a temporary byte view.
The [Python adapter](../../../src/rastropy/table/_stack.py) gives that
array to Astropy without another data copy when the column has ordinary
metadata. Richer attributes retain Astropy's copying step. The code
preserves units, complex component order and the two-part timestamps.
Native arrays and big-endian FITS columns can occur in the same stack.

## Regression and controls

On the previous wheel, the full numeric Fermi case had slowed from
57 ms in Astropy to 99 ms. The [new direct comparison](paired.md)
ran both wheels and two stock controls in separate interpreters, with
one timed operation at a time and all 24 orders. The old and new wheels
took 108.1 and 74.0 ms. The ratio was 1.46× with a paired 95% interval
of 1.25–1.78×. The two stock medians were 109.2 and 119.9 ms. The
control ratio of 0.911 misses the 5% limit. **The direct comparison is
inconclusive.** These runs cannot establish a portable speedup from
the change alone.

We first ran the [Fermi](design.md) and [ZTF](survey.md) benchmarks
while other work, including a build and tests, occupied different
logical CPUs. The two identical stock roles differed by over 5%
in every Fermi case. All three ZTF cases met the exploratory improvement
rule. The [repeat plan](repeat.md) was set after observing the first
ten Fermi comparisons. The second batch followed the end of our
other jobs. Both batches used the same inputs, one numerical thread
on CPU 2, a warm filesystem, six paired rounds and every ordering of
three roles. Each batch comprises 270 timed trials and 45 warmups.
The direct comparison adds 96 timed calls and four warmups. The
[results](METRICS.md) keep the batches separate. Shared hardware,
short series, related prefixes and multiple comparisons limit the
interpretation of the intervals.

## Observations and state

* **Fermi LAT.** The [instrument paper](https://arxiv.org/abs/1206.1896)
  describes the data. We used the first 100,000, the first million
  and all 3,776,789 rows of the [week 448 file](https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/photon/lat_photon_weekly_w448_p305_v001.fits),
  split into 5, 22 and 106 runs. The first three cases per size start
  with prepared numeric columns, Time columns or Gammapy event lists.
  The pipeline includes reading FITS, time preparation, splitting,
  construction, stacking and selecting photons from 1 GeV inclusive to
  100 GeV exclusive. An [independent check](raw/oracle.json) agreed on
  all 328,009 selected photons in the full file. The elapsed mission
  time calculation differed by less than 9 picoseconds.
* **H.E.S.S.** Four Crab observations from the [public test release](https://arxiv.org/abs/1810.04516)
  reproduced 30,129 events, 1,131 within the selected 0.2° radius
  and 46 metadata warnings per procedure. Both the combined call and
  all three successive appends dispatched to Rust. The previous wheel
  delegated the last two appends. [The record](raw/hess.json) also
  checks angular separations, metadata, post-call inputs and subsequent
  mutations. This is an untimed application check.
* **ZTF DR24.** The [IRSA survey](https://irsa.ipac.caltech.edu/Missions/ztf.html)
  supplies the [observed shard](../../../benchmarks/ztf.py). The
  first two cases used one table per light curve. The full file had
  899,259 objects prepared as 879 tables with all 18,700,759 measurements.
  We checked all five columns against input hashes. Parquet decoding
  is outside these timed regions. In the repeat the 8,192-table case
  took 1.015 s and 0.452 s (2.25×, interval 1.35–2.70×). The full
  shard took 1.689 s and 0.802 s, but the two stock controls differed
  by 8%. The latter outcome was inconclusive.

## Test and release status

**One full-suite failure remains open.** The [suite](raw/complete.log)
passed 16,513 tests and 389 subtests with 11 warnings. A time-series
guard assertion failed at byte 22 in the serialized x87 history.
The [isolated tests](raw/ambient.log) passed. Controls also saw changes
without the guard. They cannot establish the cause of this failure.
The [proof notes](PROOF.md) report the observations and limitations.
The archive verifier preserves the failure. Its `--require-clean`
option fails on this record.

The [focused wheel run](raw/focus.log) passed 638 tests. Four new
tests initially expected unit-bearing QTable columns to use Rust.
We checked Astropy's conversion to Quantity and corrected the
[dispatch expectations](raw/quantity-expectation.log). The tests now
require delegation and matching state. Both [upstream runs](raw/upstream.log)
passed the same 478 tests with five skips, 11 expected failures
and two deselections. The [Rust suite](raw/rust.log) passed 188 tests.
The [finite checks](raw/encodings.json) cover every binary16 encoding,
including NaN payloads. The [45 solver queries](raw/proof.json) apply
to index arithmetic. Neither establishes all public behavior.

The [development wheel](rastropy-0.13.0-cp312-cp312-manylinux_2_38_x86_64.whl)
and [source distribution](rastropy-0.13.0.tar.gz) produced the same
[67 installed payloads](raw/rebuild.json) on this host. An early
[verifier run](raw/verifier-initial.log) failed to expose the role
constant used in a control test. All 192 [verification tests](raw/verifier.log) passed. They
also exercise deliberately corrupted observations.

## Coverage

The [new lookup](raw/extended.json) with optional dependencies resolves
all 260 callable names from 2,848 static sites in ten projects.
Among 85 names used in multiple projects, 70 share the reference
callable or bound method. The 15 distinct ones account for 549 of
the 2,244 recurrent sites. We reran [61 earlier checks](raw/direct.xml)
and [14 companion cases](raw/consumers.xml) alongside the new stacking
tests. These are selected observations. Callable identity does not
measure acceleration, argument coverage or workload frequencies.

The [selected API inventory](../../api-inventory.md) still contains
39 guarded, 29 partial and 35 reference entries. The
[ten-project profile](../../workflow-mix.md) has zero qualifying votes
of nine required. Stacking exercises part of the Gammapy analysis.
It supplies no complete project vote and no population estimate.
