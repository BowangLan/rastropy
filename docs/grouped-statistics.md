# Grouped catalog statistics

The local `Table.groups`/`QTable.groups` interface adds guarded segmented
reductions for `np.median`, `np.std`, `np.var`, `np.min`, `np.max`,
[brightness ranges](#brightness-ranges), [NaN-aware scatter](#scatter-with-missing-visits),
[sigma-clipped statistics](#sigma-clipped-statistics),
[biweight estimators](#biweight-estimators),
[robust scatter](#robust-scatter) and
[callbacks for missing visits](#missing-visits).
Astropy already optimizes ordinary-column sum, mean and ufunc `reduceat`.
These retain its reference implementation. In particular, `np.minimum`/`np.maximum` use that
existing compiled path, whereas `np.min`/`np.max` take the generic per-group
callback path. Gains for the latter calls do not establish that Rust beats
Astropy's compiled ufunc alternative. Other callbacks and partials, including a nondefault
`ddof`, also remain reference calls. Default imports do not patch Astropy
classes or NumPy functions. The explicit
[`accelerate_tables(aggregate=True)` context](accelerate-tables.md) can route
original Astropy tables through the same guarded reducer.

## Brightness ranges

To measure the peak-to-peak magnitude of each source, leave rejected
visits in an ordinary float32 or float64 column as NaNs. Use the original
Astropy calls inside the table scope.

```python
import numpy as np
import rastropy

with rastropy.accelerate_tables(aggregate=True):
    grouped = visits["objectid", "mag"].group_by("objectid")
    bright = grouped.groups.aggregate(np.nanmin)
    faint = grouped.groups.aggregate(np.nanmax)
    span = faint["mag"] - bright["mag"]
```

Smaller magnitudes are brighter. See the [paired ZTF timing charts](benchmarks/development329/README.md).
The two extrema retain the original
precision and column metadata. Add `columns=True` to use the same
callbacks directly on `grouped["mag"].groups`. For example, if any
source has only missing visits, Astropy processes the entire magnitude
column and owns the warnings. The [assumptions and parity argument](benchmarks/development329/PROOF.md)
cover supported group sizes, signed zeros and other boundaries.

## Scatter with missing visits

Use `np.nanstd` or `np.nanvar` to measure the scatter of a source with
NaNs in a plain magnitude or flux column. These functions use ddof zero.
Keep the missing slots in the series. Dropping them first can change
the order of floating-point additions. On a table Astropy also transfers
the original unit annotation to the result, even for variance.

```python
import numpy as np
import rastropy

with rastropy.accelerate_tables(aggregate=True, columns=True):
    grouped = visits.group_by("objectid")
    std = grouped.groups.aggregate(np.nanstd)
    variance = grouped["mag"].groups.aggregate(np.nanvar)
```

Float32 stays float32. The two reductions preserve missing slots and
use the number of observed values for division. For float32 the absolute
centered difference must be zero or in [2⁻⁶³, 2⁵⁶]. One unsupported
segment or one all-NaN source sends the entire column through Astropy.
See [the ZTF measurements](benchmarks/development321/README.md) and
[the assumptions](benchmarks/development321/PROOF.md).

## Biweight estimators

Use the default Astropy callback on an ordinary numeric column. This
example keeps the original class and calculates two tables of matching
object IDs, each with one row per source.

```python
from astropy.stats import biweight_location, biweight_scale
from rastropy import accelerate_tables

def summarize(visits):
    with accelerate_tables(aggregate=True):
        groups = visits["objectid", "mag"].group_by("objectid").groups
        center = groups.aggregate(biweight_location)
        scatter = groups.aggregate(biweight_scale)
    return center, scatter
```

The `rastropy.table.Table` subclass accepts these same callbacks without
the context. Both also support `biweight_midvariance`. The Rust path
requires a complete partition of at least 128 groups. Each group has
1–4,096 samples. It keeps the visit order and the default tuning constants.
A rejected group sends its entire column to the reference reducer. The
[batch contract](robust-statistics.md#batches) describes dtype, runtime
and numeric bounds. For packed data `read_lightcurves(...).aggregate`
accepts the same functions with a different input interface.

See the [ZTF DR24 comparison](benchmarks/development256/REPORT.md) for
the cost of the callbacks and of reading, grouping and selecting sources.

## Sigma-clipped statistics

Compute one mean, median and population standard deviation per light
curve. Each group has its own median, standard deviation and stopping
iteration. The `mag` column in the output has shape `(number_of_objects, 3)`.
The third element is the clipped standard deviation in magnitudes.

```python
import numpy as np
from astropy.stats import sigma_clipped_stats
from astropy.table import Table
from rastropy import accelerate_tables, capture_dispatch

rng = np.random.default_rng(246)
visits = Table({
    "objectid": np.repeat(np.arange(256), 64),
    "mag": rng.normal(17.0, 0.1, 256 * 64).astype("f4"),
})
visits["mag"].unit = "mag"
with capture_dispatch() as calls, accelerate_tables(aggregate=True):
    curves = visits.group_by("objectid")
    catalog = curves.groups.aggregate(sigma_clipped_stats)
mean, median, scatter = catalog["mag"].T
candidates = catalog[scatter >= np.float32(0.1)]
print(calls)
```

When using `from rastropy.table import Table`, the same table expression
works without the scope. When working with just one column of a wider
Astropy table, enable the column method separately.

```python
with accelerate_tables(columns=True):
    scores = curves["mag"].groups.aggregate(sigma_clipped_stats)
assert scores.tobytes() == catalog["mag"].tobytes()
```

Pass the unmodified default function from Astropy or Rastropy. The native
path requires Astropy 7.2.4, NumPy 2.5.5, its default 8,192-element buffer
and error settings, NumPy's own NaN reducers and supported Linux x86-64
floating-point controls. It accepts a plain one-dimensional Column or MaskedColumn with
an ordinary dtype, a complete partition of 128–4,000,000 nonempty groups,
1–4,096 rows per group and up to 32,000,000 rows total.

| Input | Nonzero absolute values | Output |
|---|---|---|
| float32 | 2⁻²⁰ through 2⁴⁸ | float32 |
| float64 | 10⁻¹¹⁰ through 10¹³⁰ | float64 |
| Signed or unsigned 8-, 16- or 32-bit integer | Entire range | float64 |

Endpoints and both signs of zero are included. Either byte order works.
A masked column keeps its original group lengths for the size checks.
Clipping then removes masked positions in visit order before testing for
finite values. An empty effective group or an inadmissible visible value
delegates the whole column to Astropy. Quantity, partial functions, visible
NaNs and infinities follow Astropy, including warnings.
The [ZTF comparison](benchmarks/development246/REPORT.md)
includes a [real boundary case](benchmarks/development246/test_observed.py)
where reshaping the data and passing `axis=1` changes which sample is kept.

## Robust scatter

Use the default `median_absolute_deviation` or `mad_std` function as
the table callback. The original Astropy functions and the corresponding
Rastropy functions are supported. This example uses a named key. Each
output row contains the key and the robust scatter of its observations.

```python
import numpy as np
from astropy.stats import mad_std
from astropy.table import Table
from rastropy import accelerate_tables, capture_dispatch

visits = Table({
    "objectid": np.repeat(np.arange(256), 32),
    "mag": np.random.default_rng(241).normal(17, 0.1, 8192).astype("f4"),
})
visits["mag"].unit = "mag"
with capture_dispatch() as calls, accelerate_tables(aggregate=True):
    scatter = visits.group_by("objectid").groups.aggregate(mad_std)
print(scatter[:3])
print(calls)
```

With `from rastropy.table import Table` the same expression can run
without a context. Use a table with the group key and the desired
payload columns. Direct column aggregation on a MaskedColumn can also
use the native path under `accelerate_tables(columns=True)`.

This path requires Astropy 7.2.4, NumPy 2.5.5, its default buffer and
error settings and the supported x86-64 Linux floating-point controls.
It accepts ordinary float32 or float64 columns and the partition limits
below. For unmasked float32 MAD the magnitude of a nonzero value must be between
2⁻⁶³ and 2⁵⁰ inclusive. Float64 uses the bounds below. Dtype metadata,
visible NaNs, Quantity columns, partials and nondefault callbacks use the
reference implementation. Rust selects both medians in the original
precision. NumPy applies the same scale as Astropy for `mad_std`.
MaskedColumn uses the bounds under [Missing visits](#missing-visits).

[The ZTF study](benchmarks/development241/REPORT.md) follows the full file
through quality filtering and candidate selection. Its [proof notes](benchmarks/development241/PROOF.md)
describe the rounding assumptions and remaining limits.

## Domain and routing

A native aggregate requires at least 128 groups, each with 1–4096 rows, and a
valid increasing partition of all parent rows. A supported payload is exactly
an ordinary one-dimensional float64 or float32 `Column`. Finite native/non-native-endian,
noncontiguous, unaligned and read-only inputs are snapshotted into aligned,
C-contiguous arrays of the original precision. Float32 acceleration additionally
requires NumPy 2.5.5 and its default 8192-byte ufunc buffer; other versions or
buffer settings delegate that column. Custom tables, custom functions, custom columns,
Quantity, multidimensional and other dtype payloads delegate. The separate
rules below cover MaskedColumn and NaN-aware callbacks.
Standard Column unit/format/description/metadata attributes are preserved.

Native reduction avoids reference per-group Column slices. Arbitrary metadata
deepcopy callbacks can observe those slices, so table and ordinary-column
metadata must be bounded trees of plain dictionaries/lists/tuples and primitive
values for this optimization. Custom, cyclic, excessively deep or large trees
use the complete original aggregate before eligibility mutates caches.
Quantity columns already use their original reduction, including metadata
copying; ordinary floating columns beside them may still use Rust.

Routing is per payload column: a supported flux column may use Rust while an
unsupported masked/Quantity column follows Astropy. Key columns are copied
from the first row of each group, as in Astropy. An unsupported column raising
TypeError is omitted with the same AstropyUserWarning text and column order.
For float64, NaNs, infinities, absolute values above `1e100`, and nonzero absolute
values below `1e-100` delegate. Float32 accepts finite normal values and zeros
up to absolute `2**50`; subnormal inputs delegate. A custom NumPy floating error policy delegates the
whole operation. These restrictions keep warning and overflow behavior with
the reference implementation.

Native min/max delegate when their selected extremum is zero, retaining
NumPy's signed-zero presentation. Native variance/std support singleton and
all-zero groups exactly. Float64 nonzero constant groups and nonconstant groups whose
range is at most `1e-6` of their largest magnitude delegate: even a constant
sample can have nonzero reference variance when its mean rounds away from the
constant value. The cancellation guard is conservative and may delegate safe
columns. When any group needs this numeric fallback, the entire column is
recomputed by Astropy; no partial results are exposed.

Float32 uses a separate operation tree and retains the reference's rounded
float32 mean, subtraction, squares and variance. This preserves even the
nonzero reference scatter sometimes produced by constant samples. A subnormal
mean or nonzero variance, or a nonzero centered difference below `2**-63`,
delegates the whole column before underflow-sensitive arithmetic. Count division
alone mirrors the locked reference's integer-count promotion through float64;
centering and accumulation do not widen. See the
[float32 contract and proof obligations](float32-design.md).

Empty, small, oversized, repeated, descending, negative, floating or incomplete
partitions retain reference behavior through delegation. The private native
entry point independently validates an increasing nonempty partition, aligned
buffers and the reduction name before using slices; invalid private inputs
raise ValueError. This differs from public fallback behavior deliberately:
private native primitives have a narrower input contract.

## Containers and state

Local Table/QTable lazily attach `NativeTableGroups`, an Astropy TableGroups
subclass, while retaining the exact existing key/index objects. This also
works after reference grouping, multi-key grouping, slicing, filtering and
copying. Original Astropy tables are unchanged outside an explicitly activated
`accelerate_tables` context; custom table classes remain reference calls.
The groups object's class/module therefore differs for local containers;
this is an explicit class-identity gap alongside the existing Table subclass
distinction. Column-level `.groups.aggregate` remains Astropy's implementation.
The explicit original-table context retains original table and TableGroups
classes and their groups property instead of attaching this local subclass.

The wrapper follows Astropy's key selection, column metadata transfer,
warning handling and final table construction. Its adapted portions retain
the Astropy BSD notice in the distributed source. Inputs, group boundaries,
keys and metadata values remain unchanged by successful calls. Reference lazy
cache transitions are retained: partition admission avoids creating an extra
table-length cache, and each column's original groups cache is materialized at
the reference reduction stage. Outputs do not share
payload data with their inputs. Subsequent data/key edits and group-index
mutations are read afresh; no computed aggregate or index result cache is used. Concurrent
mutation of inputs or metadata during the whole public operation is outside the
supported domain; final construction can read original Python containers after
native calculation.
The [cache/callback audit](parity-audits/grouped-cache08/README.md) retains literal
pre-correction failures, callback warning/omission differences and the tested
correction. Its finite state observations do not establish universal cache,
allocation or callback equivalence.
Inherited pickle restoration loses grouping state as in Astropy, after which
the ordinary ungrouped reference behavior applies.

## Missing visits

The [Astropy grouping guide](https://docs.astropy.org/en/stable/table/operations.html)
uses per-source magnitude aggregation. The [masking guide](https://docs.astropy.org/en/stable/table/masking.html)
describes the distinction between missing and measured values. The oracle here
is the installed Astropy 7.2.4 with NumPy 2.5.5. The example keeps the original
classes and existing table imports.

```python
import numpy as np
from astropy.table import MaskedColumn, Table
from rastropy import accelerate_tables, capture_dispatch

row = np.arange(4096)
observations = Table({
    "source_id": row // 8,
    "flux": MaskedColumn(10.0 + row % 8, mask=row % 8 == 0, unit="Jy"),
})
with capture_dispatch() as routes, accelerate_tables(aggregate=True):
    by_source = observations.group_by("source_id")
    catalog = by_source.groups.aggregate(np.ma.median)
assert type(catalog) is Table
assert np.all(catalog["flux"] == 14)
assert not catalog["flux"].mask.any()
print(routes)
```

| Callback on the grouped **table** | Ordinary float Column | Float MaskedColumn |
| --- | --- | --- |
| `np.ma.median`, `np.ma.min`, `np.ma.max`, `np.ma.sum` | Rust | Rust, skip masked entries |
| `np.ma.mean` | Rust, input precision | Rust, float64 result |
| `np.mean`, `np.sum` | Astropy's compiled reduceat path | Rust, same rules as masked mean or sum |
| `np.min`, `np.max` | Existing Rust extrema | Rust, same rules as masked extrema |
| `np.nanmean`, `np.nanmedian` | Rust, skip quiet NaNs | Astropy |
| `np.nanstd`, `np.nanvar` | Rust, preserve positions of quiet NaNs | Astropy |
| `np.median` | Rust | Astropy, including partition warnings |
| `np.std`, `np.var` | Rust, input precision | Rust, float64 result |
| `np.ma.std`, `np.ma.var` | Astropy | Rust, float64 result |
| `median_absolute_deviation`, `mad_std` | Rust | Rust, input precision |
| `sigma_clipped_stats` | Rust | Rust, [separate limits](#sigma-clipped-statistics) |

The masked and NaN-aware routes require the default NumPy error policy, NumPy 2.5.5 and
the default 8192 buffer size for both precisions. Their additional limits
are 10 million input rows and 1 million groups per native call for the
masked reducers other than clipping and for the NaN-aware functions.
The masked reducers on MaskedColumn and the two NaN-aware scatter
callbacks on ordinary columns can handle up to 32 million
rows and 4 million groups by passing complete groups in successive calls.
Each group retains all its original slots. If any batch declines, Astropy
receives the entire column. The other NaN-aware callbacks
retain the single-call limits. These paths accept
zeros and finite absolute magnitudes in [1e-100, 1e100] for float64 or
[1e-30, 1e30] for float32, with bounds evaluated in that precision.
Only NaN-aware callbacks admit unmasked quiet NaNs. Masked sums, means,
medians and extrema ignore hidden values. Masked standard deviation,
variance and MAD admit hidden quiet NaNs such as FITS nulls. Other hidden
values must satisfy the same bounds as visible data because NumPy may
evaluate them during arithmetic. Use a soft mask stored as an ordinary
boolean vector aligned by row. Every group must contain a usable
measurement. Empty effective groups, invalid masks and selected zero
extrema delegate the whole column. In particular an all-masked group can
emit a conversion warning and promote other results from float32 to float64.
The failover preserves warning order and warning-as-error behavior.

The [FITS example](scripts.md#variability-in-a-fits-catalog) runs directly
under Astropy and through the launcher. The [masked scatter analysis](benchmarks/development273/PROOF.md)
describes how position, precision and clipping order affect the result.

### Equivalence argument and open obligations

* The input partition starts at zero, increases strictly and ends at the row
  count. Native starts omit the final sentinel and the last stop is the
  snapshot length. Thus each original row belongs to exactly one group.
  Snapshotting assumes no concurrent mutation throughout the public call.
* During compaction the first `count` slots contain exactly the valid values
  of the scanned prefix, in order. Processing a valid row appends at an
  index no greater than the current read index. Processing a missing row
  never changes that prefix. This induction establishes membership and
  preserves unread data. Middle order statistics and nonzero extrema then
  have the same mathematical targets as sorting the selected values.
* Summation leaves masked positions in place with a positive zero.
  Compaction would change the NumPy pairwise reduction tree. The masked
  mean divides the original-precision sum by the valid count in float64.
  The bridge widens float32 sums, medians and extrema losslessly, then
  casts them back when building their columns. Astropy owns key selection,
  column classes, attribute values and final table construction.
* These are algorithmic arguments under the stated assumptions. They do
  not prove bitwise equivalence for every floating-point input, NumPy build,
  CPU mode or hidden subclass state. The tests target an ordinary runtime
  with default rounding, unmodified bindings and no exceptional resource
  failures. Sticky FP flags, allocation details, tracing, warning locations,
  exact stack frames and introspection of private objects remain outside
  the comparison. The [scope](accelerate-tables.md) documents method identity.
* The [Rust tests](../rust/src/nan_segmented/masked.rs) enumerate all 256
  masks for each of seven splits of one eight-row vector. The
  [four-slot differentials](../tests/test_grouped_missing_boundaries.py)
  enumerate every word over four chosen values and a missing symbol with
  at least one valid slot. The 624 words per callback and dtype are a
  finite subdomain. The [general suite](../tests/test_grouped_missing.py)
  checks all-missing groups, dtype and endianness, live input state,
  exact output bytes and serialization, metadata, errors and independent
  subsequent edits. The [catalog measurements](benchmarks/development212/REPORT.md)
  use separate observed and synthetic inputs.

## Algorithms and evidence

Rust owns input snapshots before releasing the GIL. Median selects the middle
order statistic(s) using the existing exact-median helper; min/max select an
input value. These operations have exact, deterministic scalar targets over
finite values in the accepted domain. Signed-zero median presentation follows
the helper's NumPy-compatible mean step; zero extrema delegate. Variance/std
use the existing NumPy-style pairwise sum helper, a mean-centered two-pass
variance with default `ddof=0`, and square root for std. Each segment is
independent, so changing one group's values cannot alter another's result.

These algorithm identities are reasoning over the partition and exact
arithmetic, not machine-checked proofs. Differential tests empirically require
exact values and zero signs for median/min/max, exact keys/masks/dtypes/state,
and, for float64, `rtol=2e-12, atol=2e-12` for variance/std. Float32 tests require
exact result bits, dtype and zero signs for all five reducers on the locked
reference configuration. Neither finite exact-bit tests nor the float64 target
constitutes a proof over every accepted finite array. Reduction order, offset
conditioning, group length and platform arithmetic remain proof obligations;
conservative numeric guards reduce those risks. Numeric failures and boundary
behavior are additionally tested through reference fallback.

Reference profiling used synthetic 100,000-row, three-column catalogs with
4 or 32 observations per source and two float64 payloads. At four observations,
aggregation called the reducer 50,000 times, with Column construction/finalizers
and Python callback dispatch dominating. At 32 observations it made 6,250
reducer calls. `cProfile` substantially inflates these times, so profile timings
are attribution evidence only. Paired measurements of unprofiled public calls
are required for speed claims; this does not establish population coverage or
a universal 100× gain.

`capture_dispatch()` records `table.groups.aggregate` with a backend for each
payload reduction and a reason naming the operation. `use_backend('astropy')`
disables native reductions and is suitable for baseline calls on the same local
container class. A direct `astropy.table.groups.TableGroups.aggregate` call
also supplies an independent reference algorithm without changing global state.

The earlier three-round exploratory calibration informed dispatch thresholds.
For measured public workflows, use the [primary 0.4 results](benchmarks/reductions/results.md)
and their linked raw samples, confidence intervals, A/A screens and verdicts.
Primary medium-tier median timing ratios versus the matching Astropy calls
are approximately 1124× for median, 1139× for std, 1209× for variance, 597× for
minimum and 469× for maximum. The medium epoch-catalog pipelines, including
grouping and materialized summaries, record approximately 754× with compact
IDs and 574× with wide IDs. Large-tier pipeline point ratios are about 66×
(inconclusive under the A/A screen) and 37×, respectively; super-tier median/std
primitives record about 25× and 29×.

These tiers change cadence as well as total rows: medium uses four observations
per source, large uses 32 and super uses 256. Source counts, payload work and
grouping costs therefore differ. They are separately measured workloads,
not fixed-workload scaling measurements or extrapolations; actual counts and
distributions are recorded in each case description. The smaller super-tier
ratios also show why the medium results do not justify a universal 100× claim.

The large callback-relative ratios include removing repeated Python/Column
construction and choosing segmented algorithms. They do not establish a
1000× language advantage. In the separate 20,000-visit regular-cadence experiment,
the complete pipeline measured 457× against the same callbacks and 4.45× against
a vectorized NumPy pipeline. Median measured 1.39× against NumPy; scatter and
extrema were close to the existing vectorized/ufunc alternatives. See the named
algorithm-control comparisons in the same report. Their paired ratios are
descriptive and have no separate control/control noise screen.

The original float64 validation suite has 158 passing differential, property
and native-domain cases. Fifty of these compare accepted variance/std outputs
with **relative-only** `rtol=2e-12, atol=0` across scales `1e-99` through `1e98`
and segment lengths 2 through 4096, so the absolute tolerance cannot hide a
large relative discrepancy in tiny variances. Offset-boundary/opposing-sign
cases and fallback tests complement those samples. Passing finite tests still
does not discharge the floating-point proof obligation over the whole domain.

The separate float32 suite has 433 passing exact-bit, state and fallback cases
on the recorded x86-64 CPython 3.12 / NumPy 2.5.5 environment. These include
quiet and constant samples through 4096 rows and non-native byte order, strided,
unaligned and read-only storage. The 0.4 and 0.5 timing reports above predate
this float32 implementation and do not measure it.
