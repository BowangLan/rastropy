# Parquet tables and survey light curves

On 18,700,759 visits from [IRSA ZTF DR24](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/),
an existing Astropy calculation took **105.39 seconds** from local
file to selected catalog. Keeping the table expression and enabling
Rastropy's scope took **2.93 seconds** (35.99×). A separate API using
packed light curves took **1.17 seconds** (89.76×). Its 95% interval
was 83.91–103.27×. **None of the six complete comparisons established
a 100× speedup.**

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
  docs/benchmarks/development248/*.whl \
  'astropy==7.2.4' 'numpy==2.5.5' 'scipy==1.18.1' \
  'pandas==3.1.2' 'pyarrow==23.0.0'
```

For numeric tables with a fixed-length vector per row, change the
import and keep the [Astropy read call](https://docs.astropy.org/en/stable/io/unified_table_parquet.html).

```python
from rastropy.table import Table

catalog = Table.read("vectors.parquet", format="parquet")
```

[Table and QTable](../../table.md#parquet-catalogs) retain Astropy
fallbacks. PyArrow handles schema interpretation. The Rust decoder
checks physical page boundaries, definition and repetition levels
and dictionary codes before returning the numeric arrays.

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

## Results and interpretation

| Input records | Vector read | Scoped variability | Packed variability |
|---:|---:|---:|---:|
| 22,781 | 13.71× | 8.10× | 13.61× |
| 128,610 | 11.48× | 34.44× | 69.87× |
| 899,259 | 10.28× | 35.99× | 89.76× |

Each figure divides stock median elapsed time by the alternate median.
[The design](design.md) freezes 12 balanced rounds with stock repeats,
single-CPU affinity and warm local files. All 288 timed calls and 24 warmups
were retained. Paired intervals resample whole rounds 20,000 times.
The full-shard variability stock repeat interval was 0.976–1.033×.
For the three vector tasks the stock medians differed by more than 5%.
Their directional verdicts are **inconclusive** under the specified
control rule, despite the large observed ratios.

The vector fixtures contain the first eight visits for each object
with enough data. Constructing the rectangular files was outside
the measurement. The largest contains 311,050 rows. The variability
tasks reopen the original nested file on each call and apply the
same quality cuts. The full calculation retained 7,473,627 visits
for 47,319 per-band IDs and returned 17,100 candidates. These thresholds
illustrate variability selection. They do not validate a physical
classification. All tiers are prefixes of the same shard.

On the full input, preparing the packed data took a median **0.969 s**.
The remaining aggregation and selection took **0.202 s**. The latter
window alone reached 513.20× over the original expanded calculation.
The scoped expression reached 141.15× in that window. Both cleared
the statistical threshold for that stage alone. Even eliminating the
packed aggregation entirely would leave a median read cost close to
the complete 100× budget of 1.054 s. Reducing read time and its
variability is the clearest remaining opportunity. Separate fresh
processes peaked at 879 MiB stock, 628 MiB scoped and 255 MiB packed.
Each memory result is a single observation including imports.

## Evidence and limits

* [Installed-wheel suite](raw/complete.log) covered 18,647 passing tests,
  389 passing subtests, two CCDProc module skips and 11 warnings.
  [The CCDProc environment](raw/consumer.log) passed 772 tests including
  those modules. [Focused tests](raw/focus.log) passed 5,081 cases.
  [Rust](raw/rust2.log) passed 210 and [the verifier](raw/audit.log) passed
  267. These counts overlap. The independent sdist rebuild matched all
  73 package payloads, including the native binary.
* Both runs of the [upstream Parquet suites](raw/upstream.log) with
  pandas 3.1.2 had 124 passes, one Unicode dtype failure, seven skips
  and three expected failures. With pandas 2.3.3 each had 125 passes,
  seven skips and three expected failures. [The parity analysis](PROOF.md)
  covers the observed lazy cache differences, all 42 physical survey
  chunks, boundary conditions and the 650 mathematical checks.
* [The public-source check](raw/recurrence.json) exercised 107 names
  representing 2,581 of 2,848 statically detected direct calls in
  [ten projects](../development229/SURVEY.md). Of these names, 90 share
  Astropy objects and 17 are distinct. These are representative call
  comparisons, with no estimate of native execution frequency.
  The [API inventory](../../api-inventory.md) still has 39 guarded,
  29 partial and 35 reference entries. This study contributes no new
  qualification to [the ten-project workflow mix](../../workflow-mix.md).
  No population frequency or full behavioral equivalence follows.
