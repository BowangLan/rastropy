# Stacking event lists and numeric tables

Use `rastropy.table.vstack` in place of `astropy.table.vstack`.
The accelerated path combines numeric columns and unmasked Astropy
Time columns. With ordinary metadata, Rust fills the final NumPy
storage once for each numeric column. A later append can mix the
native output of an earlier stack with big-endian data read from FITS.
The result owns independent storage, so editing it preserves the inputs.

```python
import numpy as np
from astropy import units as u
from astropy.table import Table
from astropy.time import Time
from rastropy.table import vstack

origin = Time("2016-12-31T23:59:59", scale="utc")
tables = []
for start in (0, 2048):
    ticks = np.arange(start, start + 2048)
    tables.append(Table({"time": origin + ticks * u.s, "id": ticks}))

combined = vstack(tables, join_type="exact")
assert len(combined) == 4096
assert combined["time"][1].isot == "2016-12-31T23:59:60.000"

# A native table followed by two simulated FITS column buffers.
runs = [Table({"id": np.arange(2048, dtype=d)}) for d in ("<i4", ">i4", ">i4")]
events = vstack(runs[:2], join_type="exact")
events = vstack([events, runs[2]], join_type="exact")
assert events["id"].dtype.isnative
assert not np.shares_memory(events["id"], runs[2]["id"])
```

Existing imports, including internal aliases in applications, work in
a main-thread scope. For prepared Gammapy event lists named `runs`,
use the following.

```python
import rastropy
from gammapy.data import EventList

with rastropy.capture_dispatch() as calls, rastropy.accelerate_vstack():
    events = EventList.from_stack(runs)
    selected = events.select_energy([1, 100] * u.GeV)
print(calls)
```

A `("table.vstack", "rust", "homogeneous")` entry indicates an accelerated
table assembly. The public function retains the original argument
validation, normalization of input elements and table metadata merge.
The dispatch count reflects assembly even if that final merge fails.
The local function is a wrapper. The shallow and deep imports refer
to it, and `__wrapped__` identifies the original function.
The scoped path temporarily replaces Astropy's internal `_vstack` and
restores it on exit unless another writer replaced it. Other threads
delegate. To use the original backend, set
`RASTROPY_DISABLE_ACCELERATION=1` or use
`with rastropy.use_backend("astropy"):`.

## Eligibility

* The tested runtime is little-endian Linux x86-64, CPython 3.12.16,
  Astropy 7.2.4 and NumPy 2.5.5. The adapter checks CPython 3.12 and
  those dependency versions. Assume a standard unmodified installation,
  stable valid arrays and sufficient memory.
* After Astropy prepares the inputs, require two to 65,536 unmasked
  tables of the same supported Table or QTable class with identical
  column names. The order may vary. All three join types are supported.
  The first table determines output order. Require at least 4,096 rows
  in total and one to 1,024 columns. The aggregate column payload is
  positive and at most 512 MiB. Temporary copies and the final table
  require additional memory.
* Ordinary unindexed Column arrays must have the same NumPy type
  character for each name, no dtype metadata, matching cell shapes,
  contiguous C layout and no custom display format. Byte order may
  vary per input. Supported types include booleans, signed and unsigned
  integers through 64 bits, float16/32/64 and complex64/128. Rust
  reverses real and imaginary components separately when needed.
  Integer type characters such as `l` and `q` must match even when
  their storage widths agree.
* For an ordinary numeric column with empty merged metadata and no
  description, the result can use the new array directly. Units are
  assigned after insertion for plain Tables. Columns with richer
  metadata retain Astropy's copying step. Time columns still require
  a separate copy.
* Time arrays must be one-dimensional, unmasked and have the same
  scale, no Earth location and contiguous native float64 Julian-date
  pairs. The output retains the first input's display choices. The
  same-scale cache entries on the inputs are observable after stacking.
* Other cases use Astropy, including masked columns, dissimilar schemas,
  Quantity mixins, unit conversions in QTables, custom table classes,
  mixed time scales and TimeSeries. Column units in plain Tables
  follow Astropy's metadata rules. Assigning a unit to the merged
  column does not by itself convert the input numbers.

See the [Fermi and ZTF study](benchmarks/development239/REPORT.md),
[proof boundaries](benchmarks/development239/PROOF.md) and
[uv commands](benchmarks/development239/REPRODUCE.md).
