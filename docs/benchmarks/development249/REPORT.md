# Automatic Parquet reads and ZTF variability

On 18,700,759 ZTF observations, stock Astropy took **114.39 s** from
opening the file through selecting 17,100 candidates. With the existing
table expression and a Rastropy context manager it took **3.52 s**
(32.54×). A new packed light-curve API took **0.891 s** (128.33×,
95% interval 121.93–152.83×). Only this last result met the 100×
criterion. It requires a change to the calling code.

For the ordinary `Table.read(path)` call, the largest fixed-vector
catalog took **89.4 ms** instead of 2.07 s (23.10×, 21.77–25.80×).
It contains 311,050 rows derived from the survey. These results do
not establish 100× acceleration for 90% of downstream workflows.

[Interactive comparison](timings.html) · [All numbers](METRICS.md) ·
[Correctness and limits](PROOF.md) · [Reproduction](REPRODUCE.md) ·
[Audit](AUDIT.json) · [Raw trials](raw/measure.jsonl)

## Using the library

In a checkout run `uv sync --locked --extra parquet`. To install the
exact measured wheel into a new environment on Linux x86-64 with
glibc 2.38 or newer and CPython 3.12, run the following from the project
root. Development builds share a version number. Use the path and the
[artifact hashes](AUDIT.json) to identify the binary.

```bash
uv venv --python 3.12.16 .venv-catalog
uv pip install --python .venv-catalog/bin/python \
  docs/benchmarks/development249/*.whl \
  'astropy==7.2.4' 'numpy==2.5.5' 'scipy==1.18.1' \
  'pandas==3.1.2' 'pyarrow==23.0.0'
```

For numeric tables with a fixed-length vector per row, change the
import and keep the [Astropy read call](https://docs.astropy.org/en/stable/io/unified_table_parquet.html).

```python
from rastropy.table import Table

catalog = Table.read("vectors.parquet")
```

[Table and QTable](../../table.md#parquet-catalogs) retain Astropy
fallbacks. PyArrow handles schema interpretation. The Rust decoder
checks physical page boundaries, definition and repetition levels
and dictionary codes before returning the numeric arrays. Astropy's
[format registry](https://docs.astropy.org/en/stable/io/registry.html)
chooses the reader, including when multiple identifiers compete.
The vector path can also accept explicit `format="parquet"`.
The result is a subclass. The [state comparisons](PROOF.md) describe
the difference in lazy metadata and cached column names.

For an existing table of visits, scoped grouping retains the Astropy
expression. The benchmark includes loading, filtering, expanding the
IDs and constructing the input table in addition to this step.

```python
import numpy as np
from astropy.stats import sigma_clipped_stats
from rastropy import accelerate_tables

with accelerate_tables(aggregate=True):
    catalog = visits.group_by("objectid").groups.aggregate(sigma_clipped_stats)
    candidates = catalog[catalog["mag"][:, 2] >= np.float32(0.10)]
```

When the input has one record per light curve, a different API can
avoid expanding repeated source IDs. For the observed DR24 schema,
the following reproduces the full-shard calculation.

```python
import numpy as np
from astropy.stats import sigma_clipped_stats
from rastropy.table.lightcurve import read_lightcurves

curves = read_lightcurves("part0.snappy.parquet", minimum=100)
catalog = curves.aggregate(
    sigma_clipped_stats,
    meta={"release": "DR24", "good_visits": 100},
    unit="mag",
    description="ZTF visit magnitude",
    format=".6f",
)
candidates = catalog[catalog["mag"][:, 2] >= np.float32(0.10)]
```

## What changed in the reader

The ordinary vector reader fills each final column one row group at
a time. It avoids joining a list of decoded arrays and copying the
result again when constructing the column. A private registry view
keeps Astropy in charge of format selection without modifying the
registered readers.

The light-curve reader uses a different optimization. Time, uncertainty
and flag pages update a quality mask during decoding. A timestamp
dictionary needs one finiteness check per distinct value. The reader
still validates the references into that dictionary. It retains only
the selected magnitudes as it crosses page boundaries, with a tentative
suffix for unfinished records. A record with fewer than 100 acceptable
visits contributes to the quality counts and leaves no catalog row.
The compressed input buffer is reused only within a single call.

## Reading the results

| Records used | Automatic vector read | Existing grouping with scope | Packed variability |
|---:|---:|---:|---:|
| 22,781 | 12.20× (inconclusive) | 7.47× | 39.98× |
| 128,610 | 15.22× (inconclusive) | 34.78× | 150.53× |
| 899,259 | 23.10× | 32.54× | **128.33×** |

The repeated stock vector medians differed by more than 5% on the
two smaller inputs. Their apparent speedups fail the direction check.
On 128,610 input records the packed result has a lower 95% bound of
91.22× and a stock repeat interval of 0.946–0.999×. Both miss the
100× rule. For the full packed result the repeat interval of
0.987–1.045× lies inside the specified range. Within that job, the
read-and-filter stage alone showed appreciable drift between stock
runs. This limits conclusions about individual stages.

Peak process memory on the full variability input was 869.3 MiB for
stock Astropy, 670.9 MiB with scoped grouping and 220.8 MiB for the
packed API. On the largest vector file the automatic read used 187.2
MiB compared with 350.9 MiB for stock Astropy. Each memory figure is
a single observation in a fresh process.

[The timing design](design.md) compares two complete jobs. The vector
job reads a derived rectangular file with eight visits per source.
The variability job starts from the original nested Parquet file.
Each timing includes opening the local file, reading and filtering
or constructing the table, and producing the requested result.
Import, fixture generation, validation and dispatch tracing are
outside the timed region. The 12 rounds per size rotate two stock
calls, a control or scoped call, and the optimized route. Each route
occurs three times in each position. All 288 measurements and 24
warmups are retained. The 95% intervals resample whole rounds.

The input prefixes overlap. The tests use warm local files on one
CPU, with other host activity possible. The shorter stages in the
[measurement tables](METRICS.md) identify where the time goes.
Only the complete file-to-result time is eligible for the speed
check. Large ratios on the grouping step alone do not establish a
fast end-to-end workflow. Separate process high-water memory includes
imports and checking the result.

## Correctness across the five files

The [public IRSA ZTF light-curve catalog](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/)
uses hierarchical sky partitions. We included every order-3 partition
listed in the [release index](raw/partition_info.csv), the coarsest
order in this release. These five files contain 4,339,839 records
and 141,402,787 observations. The stock and Rust-backed paths both
counted 117,054,798 visits passing the cuts and retained 46,619,058
visits in records meeting the minimum. For each file, the retained IDs,
counts, magnitudes, sorted catalog IDs, clipped statistics, selected
IDs and selected statistics matched byte for byte. Summing per-file
counts gives 329,161 retained records and 84,092 candidates. This
selection illustrates a computational recipe. Scientific validation
of the selection thresholds or the candidates is outside this test.

[The five-file table](METRICS.md#five-file-comparison-with-stock-astropy)
reports all partitions. An independent PyArrow pass verified 210
physical chunks, including measurements that the quality cuts discard.
The stock reference batches complete objects after checking uniqueness.
The timed file, pixel 558, also matches a separate unbatched reference.
The remaining four files broaden the correctness checks only.

## Evidence and limits

* The [full wheel suite](raw/complete.log) passed 19,001 tests and 389
  subtests with 11 warnings. Two CCDProc modules skipped in that
  environment. [The CCDProc run](raw/consumer.log) passed 772 cases,
  including those modules. The [focused suite](raw/focus.log) passed
  5,435 cases. The [Rust suite](raw/rust.log) passed 212 and the
  [benchmark verifier tests](raw/audit.log) passed 355. These counts
  overlap. [Rebuilding from the source distribution](raw/rebuild.json)
  reproduced all 73 installed package payloads, including the extension.
* On pandas 3.1.2 both [upstream Parquet runs](raw/upstream.log)
  passed 124 cases and failed the same Unicode dtype expectation.
  With pandas 2.3.3 both passed 125. All four runs had seven skips and
  three expected failures. The [parity analysis](PROOF.md) describes
  the precise failure, lazy subclass state, input bounds and 856
  mathematical checks. The proofs cover isolated formulas. Execution
  equivalence across the supported domain remains an empirical claim.
* [Public-source comparisons](raw/recurrence.json) exercised 107 of
  260 detected names in automatic and forced-reference modes. These
  names occur at 2,581 of 2,848 identified direct call sites in the
  [ten releases](../development229/SURVEY.md). Ninety resolve to
  shared Astropy objects and 17 to distinct objects. This measures
  presence in source code. It does not estimate runtime coverage.
  The separate [API inventory](../../api-inventory.md) has 39 guarded,
  29 partial and 35 reference entries.
* The fixed [ten-project mix](../../workflow-mix.md) represents a
  practical engineering target. Neither survey task qualifies a full
  downstream project. The count remains zero of ten for the end-to-end
  100× requirement. Typical user frequency remains unknown.
