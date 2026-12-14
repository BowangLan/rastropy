# Reading and writing ECSV catalogs

Use the same table and writer arguments as in [Astropy’s ECSV
guide](https://docs.astropy.org/en/stable/io/ascii/ecsv.html). The
accelerated part converts scalar columns into CSV rows. Astropy constructs
the schema, serializes mixins and metadata, and writes to the destination.
On read, Rust can decode the scalar fields into typed columns. Astropy
parses the header and restores the table, units, masks and mixins.

```python
import numpy as np
from rastropy.table import Table, MaskedColumn

ids = np.arange(100_000)
flux = MaskedColumn(ids.astype("f4") * 0.01, unit="mJy", mask=ids % 17 == 0)
catalog = Table({"source_id": ids, "flux": flux})
catalog.write("photometry.ecsv", format="ascii.ecsv", overwrite=True)
restored = Table.read("photometry.ecsv", format="ascii.ecsv")
```

For an existing Astropy table, keep the original class and scope the
optimization to a block. This also works with the original `QTable` and
with `astropy.io.ascii.read` and `write` using `format="ecsv"`.

```python
import rastropy
from astropy.table import Table

with rastropy.capture_dispatch() as calls, rastropy.accelerate_ecsv():
    table = Table.read("photometry.ecsv", format="ascii.ecsv")
    table.write("copy.ecsv", format="ascii.ecsv", overwrite=True)
print(calls)
```

Look for `("table.read.ecsv", "rust", "scalar columns")` and
`("table.write.ecsv", "rust", "scalar rows")`. The local
`Table` and `QTable` enter this scope automatically for ECSV and
autodetection. A missing entry or an Astropy dispatch indicates that
the operation used the reference path.
Use `with rastropy.use_backend("astropy"):` to disable acceleration.
The default missing-value representation stores empty fields. Use
`serialize_method="data_mask"` to retain values beneath the mask.

## Supported reads

* The reader targets Astropy 7.2.4 and NumPy 2.5.5 in the default
  rounding mode. Use `Table.read(path, format="ascii.ecsv")` or a
  recognized file extension. The separate `Table.read(format="ecsv")`
  interface with selectable engines stays with Astropy.
* Acceleration requires a decoded string of 8,192 through 536,870,912
  characters and a body of at most 512 MiB in UTF-8. The header through
  the CSV names must fit within 8,192 lines and 1,048,576 characters.
  Use 1–256 columns and at least 4,096 rows. Limits are 67,108,864
  scalar cells, including at most 4,000,000 text cells.
* Supported fields include integers, binary32 and binary64 numbers,
  Booleans and single-line text. Use the standard space or comma
  delimiter and default quoting and fill policy. Astropy handles
  the recovered strings, including their masks and inferred widths.
* Custom splitters, retained reader instances, multidimensional fields,
  quoted newlines, projected numeric blanks, and many nonstandard spellings
  use Astropy. Options that pass an unopened path to the low-level
  reader, such as some `guess=False` calls, also use Astropy. On a
  declined body, Astropy processes the full data before returning
  the table or reporting a failure.
* The [read benchmarks](benchmarks/development231/REPORT.md) include
  other engines, scoped Specutils loads and large masked catalogs.
  See the [assumptions](benchmarks/development231/PROOF.md) and
  [reader tests](../tests/test_ecsv_read.py) for the checked behavior.

## Supported exports

* The current guard requires Astropy 7.2.4 and NumPy 2.5.5, a little-endian
  runtime with LF line endings and default non-legacy NumPy scalar printing.
  Testing used CPython 3.12 on Linux x86-64.
* After Astropy prepares the table, there must be 1–256 one-dimensional
  ordinary Column or MaskedColumn columns, equal length, with 4,096 through
  67,108,864 rows. A conservative upper bound of 512 MiB on the encoded row
  data also applies. Peak process memory can exceed this limit.
* Supported fields include Boolean values, 8–64 bit integers, binary32 and
  binary64 numbers, ASCII byte strings and Unicode strings of up to 4,096
  positions. Views can be non-contiguous, unaligned, read-only or byte
  swapped. Standard space and comma dialects use double quotes.
* Smaller tables, custom quoting, object or array cells, unsupported
  formats, and retained low-level writer objects continue through Astropy.
  If a field requires delegation, the whole pending body is discarded.
  Astropy still decides whether the requested operation succeeds.

## Scope and identity

The combined scope temporarily wraps methods on Astropy’s ECSV reader
and data classes. Importing Rastropy alone leaves those classes intact.
Only the owning main thread with the active context can select Rust.
Avoid concurrent class edits, mutation of input buffers, and suspending
the scope across unrelated asynchronous tasks. Code inspecting methods
during the scope can see the wrapper. The local table classes remain
subclasses. Use the scoped original for exact public class identity.

[ZTF observations and timings](benchmarks/development230/REPORT.md) ·
[Assumptions and parity limits](benchmarks/development230/PROOF.md) ·
[Differential tests](../tests/test_ecsv.py)
