# Accelerating original Astropy tables

`accelerate_tables()` temporarily enables guarded Rust grouping and selected
reductions on **original** Astropy `Table` and `QTable` instances. Existing
class imports and returned table/group classes remain Astropy's. Importing
Rastropy alone does not install this context.

```python
import numpy as np
from astropy.table import Table
from rastropy import accelerate_tables, capture_dispatch

catalog = Table({
    "source_id": np.repeat(np.arange(128), 32),
    "flux": np.arange(4096, dtype=np.float64),
})
with capture_dispatch() as routes:
    with accelerate_tables(aggregate=True):
        grouped = catalog.group_by("source_id")
        summary = grouped.groups.aggregate(np.median)

assert type(grouped) is Table
assert type(summary) is Table
```

The context reuses the [table grouping](table.md) and
[grouped reduction](grouped-statistics.md) domains. Ordinary supported integer
and Boolean keys can use Rust grouping. Supported table callbacks include
`np.median`, `np.std`, `np.var`, `np.min`, `np.max`,
[`median_absolute_deviation` and `mad_std`](grouped-statistics.md#robust-scatter), plus
[masked and NaN-aware reductions](grouped-statistics.md#missing-visits)
within their partition, dtype and numeric guards. For example,
`catalog.group_by("source_id").groups.aggregate(np.ma.median)` uses a real
column mask. For [sigma-clipped statistics](grouped-statistics.md#sigma-clipped-statistics),
use `aggregate=True` with table groups. The independent `columns=True` option
enables `column.groups.aggregate(sigma_clipped_stats)` on eligible columns.
For plain floating columns it also supports
[`np.nanmin` and `np.nanmax`](grouped-statistics.md#brightness-ranges) and
[`np.nanstd` and `np.nanvar`](grouped-statistics.md#scatter-with-missing-visits).
On masked floating columns it also supports `np.std`, `np.var`, their
`np.ma` counterparts, `median_absolute_deviation` and `mad_std`.
It temporarily wraps `ColumnGroups.aggregate` and restores it on exit.
The two options can be combined.
Other operations retain reference
execution. Quantity columns use reference reduction; supported plain floating
columns beside them can still use Rust. The default `aggregate=False` enables
grouping without changing aggregate dispatch. `use_backend("astropy")` continues to
disable acceleration inside the context.

Activate it around a whole analysis block, in the main thread. Acceleration is
limited to its owning execution context; unrelated background threads and
pre-existing asynchronous contexts use original methods. Child tasks inherit
the active context until it closes. Enter and exit in the same context. Nested,
reused or incompatible scopes are rejected before installation; ordinary body
exceptions restore the owned methods. Saved method aliases from before entry
bypass the context and remain reference calls.

The initial source-audited reference is Astropy 7.2.4. Admission checks the
original class/method bindings and helper state; incompatible versions or
modified bindings are rejected before installation. Arbitrary reloads or
monkeypatches during an active scope are unsupported. Input arrays and metadata
must remain stable during each call, including against foreign native writers.
Re-entering a fresh scope reads the source bytes again. A bounded cache of
12 parsed files uses path and complete bytes as its key. It stores read-only
descriptors of compiled functions and literal defaults. A second cache
keeps up to four sets of reducer declarations keyed by complete source
bytes. Each entry compares the live bindings, code, defaults and guard
values again. The first call in a new process pays for parsing.
Neither cache holds user columns or reduction results.

This is an explicit scoped change to class method descriptors. Class identity
is preserved, while method identity, stack inspection, warning source locations
and traceback provenance can differ. Tests of declared output, storage, cache,
warning/error classes and messages, and
restoration observations are empirical evidence; they do not prove every
possible observer, allocation failure, concurrent mutation or floating
environment invariant. The context carries no general speed guarantee and
does not establish the 100×/90% workflow target.
