# Reading numeric FITS binary tables

Use Astropy's original objects. Include the first access to columns or
data inside the scope. FITS loading is lazy.

```python
from astropy.io import fits
from rastropy import accelerate_fits_columns, capture_dispatch

with capture_dispatch() as calls, accelerate_fits_columns():
    with fits.open(path, memmap=False) as hdus:
        flux = hdus[1].data["PDCSAP_FLUX"].copy()
print(calls)
```

The [Astropy FITS table guide](https://docs.astropy.org/en/stable/io/fits/usage/table.html)
explains column definitions and field access. The
[Kepler-69 example](../examples/kepler_blocks.py) can also be run with
`--scope fits-columns --scope bayesian-blocks`. The broader
[`accelerate_fits()`](fits-images.md) scope includes column processing.
Rastropy's local Table and QTable readers opt in when FITS is requested
or the format is inferred. The original Astropy reader needs a scope.

## Dispatch and limits

The [adapter](../src/rastropy/_fits_columns.py) temporarily wraps two
private ColDefs methods on the main thread. Use a synchronous region,
with unmodified dependencies and no concurrent changes to headers,
arrays, class bindings, registry or configuration. Reflection sees the
wrappers. Already bound methods can bypass them. Other threads and
unrelated contexts delegate. The supported versions are CPython with
Astropy 7.2.4 and NumPy 2.4.6 or 2.5.5. Installation source digests and
selected runtime bindings are checked. To run stock code, use
`rastropy.use_backend("astropy")` or `RASTROPY_DISABLE_ACCELERATION=1`.

* **Binary header** dispatch uses [Rust](../rust/src/fits_columns.rs)
  for the selected column cards of an unmodified BinTableHDU header with
  at most 16,384 cards and 1–999 columns. TTYPE and TFORM must each
  occur exactly once per field. TUNIT, TDISP and TDIM are optional.
  Admitted definitions are ordinary printable single-card strings in
  standard form, with ASCII alphanumeric or underscore names. Format
  codes B, I, J, K, E, D, C and M accept an optional positive repeat
  of at most eight digits. Column values must still be lazy. Whitespace
  stripping must be enabled. Astropy verifies formats, dimensions and
  display strings. Ambiguous and extended headers delegate.
* **Numeric record** dispatch is a Python shortcut. It applies to a
  one-dimensional ndarray, recarray or FITS_rec with 1–999 named fields.
  Types are unsigned bytes, signed 16/32/64-bit integers, 32/64-bit
  floats and 64/128-bit complex. Subarrays have at most eight dimensions
  and 1–99,999,999 elements. Astropy derives the format from the actual
  field dtype and handles conversions and view assignment. Nested records,
  objects, extra field titles and dtype metadata fall back. A table with
  a delegated header can still use this step for its numeric storage.

## Why the shortcut works

[Astropy's column code](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/column.py)
constructs definitions from the header and also creates definitions
when viewing the structured array. The two operations have different
observable state. Both continue to create fresh columns.

For each admitted header keyword the decoder splits the leading ASCII
label from its nonzero decimal suffix. On this restricted language the
split is unique. Checking the upper bound and subtracting one gives the
same field as Astropy's regular expression. A bit mask rejects duplicate
attributes and requires a name and format for every field. The adapter
checks that the live keyword index identifies exactly this card. These
conditions establish the field mapping independently of card order.

For a quoted string with no embedded quotes, record-valued syntax or
continuation, the literal between delimiters equals the cached raw value.
The quoted slice retains the two delimiters. Whitespace stripping affects
the value returned for the field while preserving the raw cached text.
The parser stages the entire set. Only after every definition passes
verification are the selected caches filled. Comments, raw images and
verification flags remain untouched. On rejection the original parser
owns warning and error handling.

For these fields the name validator accepts the restricted spelling
within one card. Other descriptor validators see absent coordinate
attributes. A new Column has no listeners. Initializing those attributes
directly therefore omits no listener deliveries under the stated
assumptions. Astropy's own array setter, Delayed objects, ColDefs listener
registration and FITS_rec weak references remain active. For a record
shape, reversing dimensions to form TDIM and parsing them back preserves
the field shape. Values are never read in Rust.

## What is verified

[Differential tests](../tests/test_fits_columns.py) compare delayed and
loaded states, memory sharing, scalar and vector fields, read/write and
memmap updates, listener effects, slicing, copies, pickle behavior,
warnings, errors and cleanup. [Real-data checks](benchmarks/development294/qualify.py)
compare every loaded field, metadata and selected cache states. The
[measurement protocol](benchmarks/development294/METHOD.md) separates
column work from segmentation and the rest of the workflow. The
[boundary tests](benchmarks/development294/limits.py) use empty tables
to compare up to 999 fields, 16,385 cards and repeats up to 100,000,000.
The two largest card and repeat counts exercise fallback. These
checks cover metadata only. See the [results](benchmarks/development294/README.md).

These arguments apply to the restricted mapping and construction rules.
Complete equivalence of Python, NumPy and Astropy remains empirical.
Dependencies are assumed unchanged before importing the adapter. Source
hashes cannot detect every runtime patch. Tracebacks, warning source
locations, tracing hooks, object addresses, allocation failures and
changes to private descriptors are outside the comparison. Runtime
depends on field count and schema. Reading and decompressing large
payloads can dominate even when every eligible definition uses Rust.

## Keeping columns after a FITS file closes

On the [SDSS DR16 superset](benchmarks/development367/README.md#i-keep-fits-column-definitions-after-closing-the-file),
opening the 2.48 GB file and retaining all 97 fields after close took
1.764 s with Astropy and 0.813 s with the scope. The paired speedup
was 2.18×. This operation preserves the raw FITS string representation.

A script can read a binary table, keep a reference to its column definitions
and use a column after leaving the file context. When Astropy releases
the memory-mapped record, it can have to copy every surviving field.
`accelerate_fits_close()` lets [Rust](../rust/src/hstack.rs) gather those
columns in blocks of 64 to 256 rows. Include the **exit** from the FITS context.

```python
from astropy.io import fits
import rastropy as rt

with rt.accelerate_fits_close(), rt.capture_dispatch() as calls:
    with fits.open(path, memmap=True) as hdus:
        hdu = hdus[1]
        rows = len(hdu.data)
        columns = hdu.columns
    print(rows, columns[0].array.shape)
print(calls)
```

This example retains the column definitions after reading the data.
If you retain `hdu.data` itself, Astropy can defer the copies until
later. Keep the references your analysis needs. The scope does not
force early cleanup or close a mapping still used by another view.
Accessing files for update, non-mapped reads and small tables keep
Astropy's normal behavior. One `fits.HDUList.close` audit entry counts
a binary table, so one file can contribute more than one entry.

Use this separate opt-in scope for large, read-only, fixed-width tables.
It now handles up to 3 GiB with individual cells up to 512 bytes. The
[wide-table checks](benchmarks/development367/PROOF.md) cover both the
larger layouts and ordinary [`Table(records)` copies](table.md#copying-columns-from-structured-arrays).
The earlier [Fermi measurements](benchmarks/development364/README.md)
used a 512 MiB limit and 64-row blocks. See the [file lifetime rules](benchmarks/development364/PROOF.md)
and [complete Fermi example](scripts.md#observatory-and-spacecraft-positions).
