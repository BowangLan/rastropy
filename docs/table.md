# Catalog table operations

`rastropy.table` retains Astropy's column/container machinery and adds native
indexing for `Table.group_by`, `QTable.group_by`, `unique` and `join`.
It also speeds up selected text reads and [ECSV reads and writes](ecsv.md). Public calls
follow Astropy 7.2. Importing the module leaves Astropy methods and registries
intact. The ECSV scope temporarily wraps methods on the original reader and
data classes.

## Copying columns from structured arrays

If you already have a large structured array or FITS record, you can
keep your original Astropy imports and constructor. Both calls below
build an independent table. Use a fresh record each time because Astropy
can cache scaled numbers and decoded strings on first access.

```python
from astropy.io import fits
from astropy.table import Table
import rastropy as rt

original = Table(fits.getdata(path, 1, memmap=True))

with rt.accelerate_table_records(), rt.accelerate_fits_text():
    fast = Table(fits.getdata(path, 1, memmap=True))
```

Astropy asks for each field in order, then normally copies one column
at a time. [Rastropy](../src/rastropy/table/_records.py) passes the
resolved arrays to [Rust](../rust/src/hstack.rs#L128), which copies
several fields from each block of rows. The optional
[text scope](fits-text.md) decodes eligible fixed-width ASCII fields.
Astropy still constructs each column, sets units, copies metadata and
handles the remaining conversions. The same scopes work with `QTable`.
With `from rastropy.table import Table, QTable` the local subclasses
try the record path automatically and enable text conversion when
resolving fields of an eligible FITS record.

The [SDSS import charts](benchmarks/development367/README.md) compare
copying alone with copying and text conversion. On 1,440,615 rows the
full import took 4.489 s with Astropy, 3.850 s with Rust copies and
1.209 s with both scopes. Each measurement starts from a new file open.

The fast path targets unmasked, copying constructors with no dtype
conversion, 16,384 to 16,777,216 rows, 8 to 4,096 fields and 1 MiB to
3 GiB of records. Budget for the input, all copies and any decoded text.
The [contract and tests](benchmarks/development367/PROOF.md) give
the exact version, field and ownership conditions.

* To share storage, retain your existing `copy=False` call. It stays with
  Astropy. To read FITS metadata and masks use [`Table.read`](#reading-fits-catalogs).
  Constructing from the record alone does not recover header units.
* To retain low-level FITS column definitions after a file closes, see
  [`accelerate_fits_close()`](fits-columns.md#keeping-columns-after-a-fits-file-closes).
* For tuples, dictionaries and lists of `Row` objects, see the separate
  [row constructor](#constructing-tables-from-rows).

## Constructing tables from rows

For [row-oriented input](https://docs.astropy.org/en/stable/table/construct_table.html#list-of-rows)
keep the same `Table` or `QTable` class and the same arguments.

```python
from astropy.table import Table
import rastropy

original = Table(rows=records)
with rastropy.accelerate_table_rows():
    accelerated = Table(rows=records)
```

* For dictionaries with the same key order, Rust checks each key and
  groups the values by field. For tuples and lists pass `rows=records`
  and optionally `names=names`. A positional list of lists still means columns.
* For a list of `Row` objects from one numeric table, Rust validates the
  indices and NumPy selects whole columns. Astropy builds the result.
  As with the stock row constructor, source column descriptions, units
  and formats are lost on scalar extraction. Use ordinary table slicing
  if you need to keep those attributes.
* Importing `Table` from `rastropy.table` enables the same row preparation
  directly. Use the temporary scope on the main thread for Astropy imports.
  Keep inputs unchanged during construction. Missing fields, masks, mixed
  types, custom row classes and small lists use the original initializer.

[Compare SDSS rows, tuples and dictionaries](benchmarks/development334/README.md)
and see the [limits and evidence](benchmarks/development334/PROOF.md).
To run the same [Python script](../examples/catalog_rows.py) on 10,000
simulated records twice, start at a release-built clone.

```sh
out=$(mktemp -d)
uv run --locked --no-sync python examples/catalog_rows.py "$out/stock.fits"
uv run --locked --no-sync python -m rastropy --scope table-rows --audit \
    examples/catalog_rows.py "$out/scoped.fits"
cmp "$out/stock.fits" "$out/scoped.fits"
```

## Stable sorting and index construction

Use `with rastropy.accelerate_column_sort():` around `table.add_index("id")`,
`table.argsort("mjd", kind="stable")` or `table.sort("mjd", kind="stable")`
to accelerate eligible numeric and byte string Columns. The local Table and QTable
classes also accelerate eligible single-key calls directly. Default
quicksort requests retain Astropy's ordering. See the [domain, algorithm
and tests](benchmarks/development259/PROOF.md) for numeric columns.

For a FITS catalog with nearly sorted names, use the same scope
around the original call.

```python
with rastropy.accelerate_column_sort():
    catalog.add_index("name")
```

Rust orders the byte strings by shifting larger keys only. Equal names
keep their original order. The attempt has a linear work limit. If it
would move too many keys, Astropy sorts the original column. The
[modeled bounds and input rules](benchmarks/development350/PROOF.md)
include S1–S64 names, positive row strides through 4,096 bytes and
4,096–32,000,000 rows. The [paired charts](benchmarks/development350/README.md)
compare indexing and full catalog retrieval in two input orders.

## Exact times and windows

Use `accelerate_index_lookup()` for scalar timestamps, lists of scalar
times, and inclusive windows on a single ordinary Time index. It works
with `loc` and `loc_indices` on existing Astropy Table, QTable, TimeSeries
and BinnedTimeSeries objects. A missing time delegates the batch to Astropy.
`accelerate_time_order()` can also speed initial time index construction
when the dates are already chronological. The [Kepler example](benchmarks/development303/README.md)
and [contract](benchmarks/development303/PROOF.md) cover both scopes.

## Direct batch selection with Table.loc

When the desired result is a table, keep the name or integer query
in one expression. For example, use an existing Astropy Table with
an index on quasar name.

```python
import rastropy

with rastropy.accelerate_index_lookup(), rastropy.accelerate_indexed_slicing() as scope:
    selected = catalog.loc[names]
print(scope.counts["direct_gathers"])
```

When eligible, Rastropy passes the private row vector straight from Rust
to the table slice. The path requires an ordinary Astropy Table with
standard Columns and a valid full index, at least 32 requests, at least
128 matching positions, and the [slicing checks](benchmarks/development348/PROOF.md).
Each request can still select multiple bands. Use
`accelerate_index_lookup(direct=False)` for the previous conversion
through a Python list. Use `catalog.loc_indices[names]` if you want
the row numbers. Its public return type stays the same.

[Timings for names and integer IDs](benchmarks/development348/README.md)

## Batch lookup by catalog name

Read a FITS table as usual, add an index and supply a list of at least
32 text names or a NumPy Unicode array. Each target returns all its
bands in the order stored by the index.

```python
from astropy.table import Table
import rastropy

catalog = Table.read("photometry.fits")
catalog.add_index("name")
with rastropy.accelerate_index_lookup():
    positions = catalog.loc_indices[names]
    selected = catalog.loc[names]
```

Use either line inside the scope. The first gives row numbers, the second
a table. Both use the same Rust lookup on supported fixed-width ASCII
names of up to 32 characters. Pass text even when FITS stores bytes.
Astropy treats a raw NumPy byte array differently. Missing names and
unsupported inputs delegate the full request to Astropy.

For dense requests, Rust builds a temporary hash table of the groups
of equal names. It compares entire names even on a hash collision.
This path needs at least 64 requests, at least one request per eight
index rows and the same storage width of 8–32 characters after conversion.
The hash table alone uses up to 64 MiB. Smaller batches, mismatched
widths or excessive collisions can still use the ordered search.
Use `accelerate_index_lookup(dense_names=False)` to skip the hash table.
In a dispatch audit, `table.index_lookup.runs` identifies the dense
algorithm within `table.index_lookup`. Both events refer to one call.

To select a table from those positions, the slicing scope can convert
the list just once for all columns.

```python
with rastropy.accelerate_indexed_slicing():
    selected = catalog[positions]
```

This supports lists of 128 to 4,000,000 in-bounds nonnegative Python
integers or NumPy intp scalars on ordinary unmasked, unitless tables
with up to ten million rows. For a full sorted index and a dense
selection of distinct rows, Rust can also compute the copied index's
new row numbers. Astropy retains its rules for rebuilding an index,
repeated positions and invalid requests. See the
[full conditions and limits](benchmarks/development336/PROOF.md).

Run the [offline example](../examples/catalog_names.py) with its
original Astropy imports. On a supported build the audit shows one
ASCII lookup and one position conversion. The small selection in this
example leaves index rebuilding to Astropy.

```sh
uv run --locked python -m rastropy --scope index-lookup --scope indexed-slicing \
    --audit examples/catalog_names.py selected.fits
```

See the [lookup contract](benchmarks/development345/PROOF.md)
and the [SDSS selection charts](benchmarks/development345/README.md).

### Selecting packed rows

The same slicing scope can collect rows from a packed table in Rust.
A typical example is a FITS binary table where every field still uses
the same record array. Rust reads whole records and separates them into
independent columns. Astropy sets up the returned Table and its index.
Look for `table.gather.records` in the [dispatch audit](../README.md).

This route needs an ordinary unmasked Astropy Table with 2–256 unitless
scalar columns, plain metadata and no multi-column index. The scope accepts
an eligible list as above or a contiguous native NumPy intp vector.
It requires at least 4,096 positions, at most 4 million, records up to
4,096 bytes and output fields totaling at most 512 MiB. Layouts with
padding, missing fields or detached columns use column slicing.
Use `accelerate_indexed_slicing(records=False)` to keep list conversion
and index acceleration while collecting columns through Astropy.

[Supported domain and proof limits](benchmarks/development347/PROOF.md) ·
[SDSS benchmarks](benchmarks/development347/README.md)

## Batch lookup by observation ID

Build the index once and request many IDs together. The same code works
on an existing indexed Table or QTable. The result follows the order of
the requests, including all rows for repeated IDs.

```python
import numpy as np
from astropy.table import Table
from rastropy import accelerate_index_lookup

visits = Table({"objectid": np.repeat(np.arange(500, dtype=np.int64), 4)})
visits.add_index("objectid")
targets = np.arange(200, 100, -1, dtype=np.int64)
with accelerate_index_lookup():
    selected = visits.loc[targets]
    positions = visits.loc_indices[targets]

assert len(selected) == len(positions) == 400
```

Use `loc_indices` when positions suffice. Use `loc` to gather a table.
For a composite index pass a list of tuples to `loc.with_index("field", "id")`.
The scoped lookup works on the current index and keeps no private copy
between calls. Missing IDs delegate the entire request to Astropy, which
raises the first key error. Small requests, slices and unsupported types
also go to Astropy. The local `rastropy.table` classes enable lookup
directly using subclasses of Astropy's proxies.

Read the [integer input rules and proof](benchmarks/development258/PROOF.md)
and the [ZTF timing study](benchmarks/development258/REPORT.md).

## Parquet catalogs

Install the optional dependencies with `uv sync --locked --extra parquet`.
For a local file containing arrays of equal length in each row, use the
ordinary Astropy interface with the Rastropy table import.

```python
from rastropy.table import Table

catalog = Table.read("vectors.parquet", include_names=["objectid", "mag", "magerr"])
```

The fast path targets Astropy 7.2.4, NumPy 2.5.5 and PyArrow 23.0.0 on
little-endian systems with `pread`. Astropy requires pandas too. It reads
4,096 through 32 million rows from a local regular file. Specify
`format="parquet"` or let Astropy identify a `.parquet` or `.parq` path.
Astropy resolves competing formats and applies units and descriptions.
User-provided readers keep their usual precedence. Selected columns
must be non-null int32, int64, float32 or
float64 scalars or fixed-length vectors of up to 4,096 elements.
At least one selected column must be a vector. Snappy and uncompressed
V1 pages with plain or dictionary encoding can qualify. Restrictions on
metadata, page and column sizes also apply. Other calls use Astropy,
including schema-only reads, filters, file objects, serialized mixins
and user-registered readers. Keep input files unchanged during reading.

### Variable-length light curves

This separate extension uses a struct of aligned Parquet lists, as in the
[IRSA ZTF DR24 HATS catalog](https://caltech-ipac.github.io/irsa-tutorials/ztf-lightcurves/).
All field names are configurable. The default scalar fields are
`objectid` and `nepochs` (int64). The `lightcurve` struct contains
`hmjd` (float64), `mag` and `magerr` (float32), and `catflags` (int32).

On systems with `os.preadv`, the reader can reuse a private input buffer
across row groups. When the four compressed list columns fit in 96 MiB,
Rust can apply quality cuts directly to decoded pages and dictionary
entries. Long records can span several pages. Larger batches and platforms
without `preadv` keep the individual column decoder. Unsupported encodings
use PyArrow. The result arrays are independent of the input buffer.
See the [five-field validation](benchmarks/development249/PROOF.md).

```python
import numpy as np
from astropy.stats import sigma_clipped_stats
from rastropy.table.lightcurve import read_lightcurves

curves = read_lightcurves("part0.snappy.parquet", minimum=100)
catalog = curves.aggregate(sigma_clipped_stats, unit="mag")
candidates = catalog[catalog["mag"][:, 2] >= np.float32(0.10)]
```

`limit` restricts records before filtering. Each sample must have zero
flags, finite time and value, and finite positive error. `minimum` applies
to each record after those cuts. Null records, inconsistent list lengths
or null measurements raise `ValueError`. Empty lists contribute no visits.
The returned `ids` and `counts` arrays describe contiguous slices of
`values` in file order. `raw_visits` and `good_visits` include records
below the minimum. The full input for ordinary Astropy grouping is
`Table({"objectid": np.repeat(curves.ids, curves.counts), "mag": curves.values})`.
The summary orders rows by ID, combines repeated IDs and takes the
Astropy path for unrecognized callbacks. For eligible distinct IDs,
the library computes each summary in visit order and sorts the much
smaller result. No data are cached across reads.

### Keeping rejected visits in place

For grouped population variance or standard deviation the position of
each missing observation can affect rounding. Use `masked=True` to keep
every original slot of a qualifying record, including the hidden bits.
The eligibility threshold still counts only good visits. The resulting
`counts` are the original lengths of qualifying records. The concatenated
`values` is a writable float32 NumPy masked array.

```python
import numpy as np
from astropy.stats import mad_std, sigma_clipped_stats
from rastropy import accelerate_tables
from rastropy.table.lightcurve import read_lightcurves

curves = read_lightcurves("part0.snappy.parquet", minimum=20, masked=True)
visits = curves.to_table(unit="mag", description="PSF magnitude")
with accelerate_tables(aggregate=True):
    groups = visits.group_by("objectid").groups
    raw = groups.aggregate(np.std)
    robust = groups.aggregate(mad_std)
    clipped = groups.aggregate(sigma_clipped_stats)
```

The reader and `to_table()` are extensions. The latter returns an
independent original Astropy Table. The grouping and callbacks work
with that table or with an existing table, including one read from FITS.
With eligible integer keys and ordinary one-dimensional numeric
MaskedColumn payloads, grouping gathers values and masks with the same
stable permutation. Hard masks, masked keys and non-contiguous masks
retain the original slicing and copying path. The [scatter guide](grouped-statistics.md#missing-visits)
describes the callback limits. Without positional buffered reads, or
if the compressed columns exceed the 96 MiB limit, the masked reader
uses PyArrow. The default compact reader remains unchanged.

The [catalog example](../examples/ztf_catalog.py) reports ordinary and
robust scatter plus the clipped mean, median and standard deviation. It
uses a minimum of 20 good visits per record. Run from a checkout with
the Parquet extra and a local ZTF DR24 HATS file.

```sh
uv run --locked --extra parquet python -m examples.ztf_catalog \
    part0.snappy.parquet --limit 4096 --output sources.ecsv
```

Omit `--limit` for the entire file. Grouping requires room for the
expanded table and a sorted copy. The example refuses to overwrite an
existing file and reports an error if no records qualify. See the
[comparison design](benchmarks/development274/METHOD.md) for a separate
selection experiment and the [earlier measurements](benchmarks/development248/REPORT.md)
for the compact reader.

## Copying grouped rows

For a catalog grouped on a single integer field, Rust can sort consecutive
runs of equal keys and copy each run directly into the output columns.
An object may occur in several runs. Rows with the same key retain their
input order even when separated in the input. For shuffled data or
multiple keys, the existing stable permutation can gather each column
once. The direct `unique` path picks the surviving input positions before
building the result. None of these operations modify the input table.

```python
import numpy as np
from astropy.table import Table
from rastropy import accelerate_tables
from rastropy.table import unique

visits = Table({
    "objectid": np.repeat(np.arange(512)[::-1], 16),
    "hmjd": 60000.0 + np.tile(np.arange(16), 512),
    "mag": np.linspace(18.0, 19.5, 8192).astype("f4"),
})
with accelerate_tables():
    grouped = visits.group_by("objectid")
last = unique(visits, keys="objectid", keep="last")
assert np.array_equal(last["hmjd"], grouped["hmjd"][grouped.groups.indices[1:] - 1])
```

`first` and `last` use the stored order. `none` keeps only keys seen
once in the entire table. For the direct selection, import `unique`
from Rastropy. Astropy's original `unique` still calls its own group
and slice code and can use scoped grouping. Local `rastropy.table.Table`
and `QTable` provide native grouping without a scope.

The direct copy implementation requires the ordinary grouping guards
below plus Astropy 7.2.4 and NumPy 2.5.5, 4,096 through 32 million
rows, C-contiguous ordinary numeric Columns, simple metadata,
and at most 4,096 bytes per row per column. Integer key widths of 1,
2, 4 and 8 bytes and either byte order are eligible. The table must
use unmasked keys and may include the soft-masked payloads described
above. Other layouts, Quantity and text payloads retain the previous construction
or use Astropy. See the [contract and checks](benchmarks/development247/PROOF.md).

## Sorting catalogs

The local `Table` and `QTable` use Rust for eligible numeric multi-key
`argsort`. In-place `sort` calls that same method and keeps Astropy's own
column updates. With original classes, the following scope temporarily
wraps `astropy.table.Table.argsort` on the main thread.

```python
import numpy as np
import rastropy
from astropy.table import Table

visits = Table({
    "objectid": np.repeat(np.arange(512)[::-1], 8),
    "hmjd": 60000.0 + np.tile(np.arange(8), 512),
    "mag": np.linspace(18.0, 19.5, 4096),
})
with rastropy.accelerate_table_sort() as scope:
    order = visits.argsort(["objectid", "hmjd"])
    visits.sort(["objectid", "hmjd"])
assert scope.restored
```

`order` indexes the **original** rows. `sort` mutates the table and returns
`None`. Scope entry changes method identity process-wide. Enter once around
multiple calls and avoid nesting or concurrent rebinding. Earlier bound
methods, calls outside the active context and worker threads on original
tables continue through Astropy. Use `rastropy.use_backend("astropy")`
to disable acceleration.

On Astropy 7.2.4 and NumPy 2.5.5 the fast path accepts ordinary unmasked,
unindexed tables of 4,096–32,000,000 rows. Choose 2–8 distinct names, or
use `argsort()` for all columns (1–8). Eligible scalar columns contain
Booleans, signed or unsigned integers through 64 bits, or float32/64,
including ordinary Quantity values and either byte order. Selected
columns may be strided. Both stable and default ordering preserve the
reference tie permutation, including the reverse view. A single explicit
key, masked data, mixins such as Time, and unsupported layouts go to
Astropy. See the [contract](benchmarks/development245/PROOF.md) and
[measured costs](benchmarks/development245/REPORT.md).

## Stacking tables

`hstack` adds columns from one or more tables **in row order**.
Check the IDs first. Two tables with the same number of rows can
still describe different objects. For shuffled catalogs use a keyed join.

```python
import numpy as np
from astropy.table import Table, hstack
import rastropy as rt

photo = Table({"id": [7, 12], "flux": [13.5, 9.7]})
redshift = Table({"id": [7, 12], "z": [0.4, 0.7]})
if not np.array_equal(photo["id"], redshift["id"]):
    raise ValueError("different objects or row order")

original = hstack([photo, redshift], join_type="exact")
with rt.accelerate_hstack(), rt.capture_dispatch() as calls:
    accelerated = hstack([photo, redshift], join_type="exact")
assert accelerated.colnames == original.colnames == ["id_1", "flux", "id_2", "z"]
print(calls)
```

You can also import `hstack` from `rastropy.table` or
`rastropy.table.operations`. Rust resolves repeated names and copies
compatible numeric, boolean and fixed-width text fields into independent
NumPy arrays. Astropy constructs the table and merges metadata. Masking,
unequal lengths, mixins and custom naming rules use Astropy.
[Compare the DR9 timings](benchmarks/development362/README.md),
[check the input limits and tests](benchmarks/development362/PROOF.md)
or [try the DR9 example](scripts.md#stacking-matched-fits-catalogs).

[`vstack`](stacking.md) combines homogeneous numeric columns and
unmasked Time columns. The deep import from `rastropy.table.operations`
uses the same implementation. With original imports, use
`with rastropy.accelerate_vstack():` around existing calls.
The [event stacking study](benchmarks/development239/REPORT.md)
also covers incremental updates and two-part time storage.

## Reading FITS catalogs

For FITS, the local classes enable [column conversion](fits-text.md)
inside the original reader. Use `character_as_bytes=False` for Unicode
identifiers. The default keeps byte columns. Numeric fields of FITS
ASCII tables can qualify with either setting. For binary tables with
packed flags, [bit conversion](fits-bits.md) runs automatically during
eligible reads. Use `accelerate_fits_bits()` around edits and file
writes to include packing.

### Reading and writing FITS tables

Import `Table` from `rastropy.table` to get the mask check automatically
when reading with `format="fits"` or automatic format detection.
The local Table also enables packing during eligible writes.
The local QTable uses the same read checks and keeps Astropy's output
path. To keep the original class identity, use an explicit scope
around the Astropy calls. Write to a new file.

```python
from astropy.table import Table
import rastropy

with rastropy.accelerate_fits_tables():
    catalog = Table.read("photometry.fits")
    catalog.write("copy.fits")
```

On a local binary table with at least 4,096 rows, Rust can check
unscaled fixed-width fields for missing values before Astropy builds
the columns. One NaN or an ambiguous text value restores Astropy’s full
mask checks for the entire table. Tables containing vector columns or
units may qualify for this read even when writing requires Astropy.
Memory mapping, scaling, multiple table HDUs and declared nulls stay
with Astropy.

For simple scalar output, Rust packs records in FITS byte order.
Astropy handles header creation, file access and overwrite errors.
The private temporary view delegates field cleanup to the owning
record. Use `rastropy.capture_dispatch()` to check for
`fits.table_read` and `fits.table_write` independently.
See [timings](benchmarks/development349/README.md) and
[limits and equivalence arguments](benchmarks/development349/PROOF.md).

### Numeric masks on FITS reads

For tables that contain NaNs, keep the original class and opt into
the numeric scan. The code below reads a local SDSS catalog.

```python
from astropy.table import Table
import rastropy as rt

with rt.accelerate_fits_tables(masks=True):
    catalog = Table.read("DR16Q_v4.fits")
```

On 750,414 DR16Q rows, Astropy took 1.337 s. This option took
935 ms, including the creation of 19 masked columns. The same option
accepts selected binary tables such as
`Table.read(path, hdu="EXP_FIBERMAP")`. Use the default missing-value
policy. `memmap=True` changes that policy and skips this optimization.

Rust prepares the NaN tests for eligible float and complex fields
in packed rows. Astropy handles strings, integer nulls, fill values,
units, column construction and file access. The writer is unchanged.
Supported tables have 4,096 or more rows, at most 256 columns and
at most 3 GiB of records. Smaller, scaled or variable-length tables
use Astropy. The scope also accepts `QTable.read`. Use
`rt.capture_dispatch()` to look for `fits.table_read` with reason
`numeric masks`. The [eight-catalog comparison](benchmarks/development377/README.md)
covers the original reader and both Rastropy settings. See
[assumptions and parity limits](benchmarks/development377/PROOF.md)
and [the script example](scripts.md#make-a-sky-map-from-a-fits-table).

## Reading fixed-width catalogs

```python
from rastropy.table import Table

catalog = Table.read(
    "catalog.txt", format="ascii.fixed_width_no_header",
    names=["source", "ra", "dec", "z"],
    col_starts=[0, 18, 29, 40], col_ends=[17, 28, 39, 46],
    include_names=["ra", "dec"], guess=False,
)
```

This example assumes data rows only. Both ends of each column are inclusive,
counting from zero. The [SDSS example](../benchmarks/fixed_width.py) shows
how to skip a data dictionary. For a standard `Table` or `QTable` use an
explicit `ascii.fixed_width`, `ascii.fixed_width_two_line`,
`ascii.fixed_width_no_header`, `ascii.cds` or `ascii.mrt` format.
FITS and ordinary CSV still use their usual readers. [ECSV](ecsv.md)
has a separate path for scalar columns.

The optimized route targets Astropy 7.2.4 with NumPy 2.5.5. It needs a string
or a standard local path, standard registry and converters, and between 32
and 5 million filtered ASCII rows. Limits are 512 input columns, 32 million
selected cells and 1 GiB of decoded row bytes on the splitter path. The
limits on individual stages do not bound peak memory.
Streams, user splitters and explicit converters or fill values use Astropy.
Rust can split typed CDS and MRT data, while Astropy always converts them.
For fixed-width numeric inference, blanks or unsupported spellings send the
entire column to the original converter chain.

For the three ordinary fixed-width formats a second optimization can index
a string or local file directly. It accepts at least 512 characters or file
bytes, through 256 MiB, with standard comment and header rules. The caller
can set a nonnegative data start through 4,096 and a nonnegative data end.
Both the default guess policy and `guess=False` are supported. A single gzip
member with an ordinary header can be decoded by bundled libdeflate. The
decoded size must be at most 256 MiB and at most 256 times the compressed
size. The original Astropy inputter handles unsupported files, including
concatenated members and unusual line breaks. An attempted read can open
an unsupported file twice. This path assumes a stable regular file.

Use `with rastropy.capture_dispatch() as calls:` around a read. A
`table.read` reason beginning with `gzip,` indicates native decompression.
An `indexed,` reason indicates the indexed text path, which can also run
after Astropy has decompressed a file. A `fixed width:` prefix indicates
the original per-column accelerator over Astropy's data lines.

The local descriptor supplies per-call input and splitting hooks and
removes their arguments from the completed read trace. Astropy still owns
the process-wide trace. Concurrent inspection, custom registry mutation and
a custom reader observing a call in progress fall outside the tested scope.
The original `astropy.table.Table.read` and `astropy.io.ascii.read` are
unchanged. To disable acceleration use `with rastropy.use_backend("astropy"):`.
See [parity conditions](benchmarks/development218/PROOF.md) and
[measurements](benchmarks/development218/REPORT.md).

## Native domain for integer indexing

Grouping and uniqueness require at least 4,096 rows and one to eight distinct
column names, supplied as a name or an ordinary list/tuple of names. Each key
must be one-dimensional boolean, signed integer or unsigned integer data;
integer widths of 1, 2, 4 and 8 bytes are supported. Full-width `uint64`, including
values above `2**63` and its maximum value, never passes through floating-point
encoding. `unique(keys=None)` uses this path only if all columns together meet
these key restrictions. The first listed key is the primary sort key.
Native and non-native endian columns, noncontiguous buffers and read-only keys
are supported: Python normalizes alignment, layout and native byte order or
builds the encoded key matrix, then Rust owns a snapshot before detached
computation.
The output retains the original key dtypes and byte order through reference
column construction. Empty/tiny inputs and unsupported keys use Astropy.
Mask-free `MaskedColumn` keys are accepted; any actual key mask delegates.
Payload reduction eligibility is separate from key eligibility; the
[grouped-reduction contract](grouped-statistics.md) describes guarded float64
and float32 columns.

Supported containers are exactly Astropy's `Table`/`QTable` and rastropy's
`Table`/`QTable`. Custom table or column subclasses, existing table indices and
unsupported mixins delegate. Payload columns may be standard `Column`,
`MaskedColumn` or, for grouping/uniqueness, ordinary `Quantity`. Payload masks,
units, shapes, descriptions, formats and metadata remain Astropy-managed.
External array/Table grouping keys, repeated key names, more than eight keys,
float/string keys and unsupported `unique` options delegate. Reference failures
and even argument-state effects, such as `unique(..., silent=True)` removing
masked keys from the supplied key-name list, remain reference behavior.

In 0.7, native joins require nonempty inputs and at least 8,192 combined rows.
They accept one to eight distinct named boolean/signed/unsigned integer keys
with matching kind and byte width on each side; byte order may differ.
`keys` is an ordinary name/list/tuple, or `None` to use all shared names when
they satisfy these restrictions. Alternatively, supply both `keys_left` and
`keys_right` as paired name/list/tuple arguments, with `keys=None`. Each side
has one to eight distinct names, and the two lists have the same length.
Differently named key columns remain separate original payload columns in the
result, including reference suffix handling for collisions.

Complete key tuples may be unique on both sides, or have linear duplicate
matches: for every complete key, at least one side has at most one row. Partial
key values may repeat freely. Linear duplicate matching additionally requires
**NumPy 2.5.5, Astropy 7.2.4, 64-bit `np.intp`**, the compiled ranked-join binding,
and at most `2**31 - 1` rows per side. Other versions retain the reference
duplicate matcher. If any key has multiple rows on both sides, the entire join
uses reference matching. This deliberately excludes native many-to-many
Cartesian expansion; the admitted output has at most the combined input rows.

Supported join types are inner/left/right/outer. `keep_order=True` is supported
for inner/left/right; outer-order warnings retain reference behavior through
delegation. Joins accept exactly ordinary Astropy/rastropy `Table` containers
with standard `Column`/`MaskedColumn` payloads and no actual key masks. QTable,
Quantity/mixin payloads, custom matching functions, unsupported key arguments
and option forms delegate. Custom output naming and metadata-conflict policies
use Astropy helpers. Existing indices or detected noncanonical cached column
information also select reference behavior. The reference's reserved
temporary-column collision under `keep_order=True` delegates.

## Algorithms and correctness obligations

The original single-int64 path remains in place. Other supported keys are
encoded into a key-major `uint64` matrix: unsigned and boolean values retain
their integer order, while signed values are sign-extended modulo `2**64` and
have bit 63 flipped. This maps every supported signed width monotonically,
including extrema, without float conversion. Rust performs stable LSD radix
passes over each encoded column, visiting columns from last listed to first
and bytes from least to most significant. Order and scratch buffers are shared
across columns. Bytes identical within a column are skipped because their stable
counting pass is the identity; an XOR-derived variation mask identifies them.
Boolean encoding uses logical 0/1 values, including noncanonical nonzero true
storage bytes. Original output columns retain their stored bytes and dtypes.

Each counting pass preserves incoming order. Induction over bytes orders one
column; processing the least-primary key first then preserves its ordering within
equal higher-priority keys. The resulting lexicographic order preserves original
row order for equal complete key tuples. Group boundaries are exactly positions
where any sorted key changes,
including zero and final row count for nonempty inputs; the empty input returns
empty boundaries. This is a mechanical exact-integer argument, not a machine-checked
proof of the Rust code. No floating-point approximation occurs in matching.

The 0.6 path also compresses long adjacent runs of identical
complete key tuples. A cheap sample can select the attempt, but an exact full
scan must confirm at most `floor(rows/8)` runs. Rust sorts the representatives
with the same stable radix ordering, then expands each original row span.
Equal complete keys from nonadjacent runs merge into one group. Stability of
the representative sort keeps these spans in original order, and expansion
preserves order within each span. Therefore both row order and boundaries
match sorting every row. The sample can change execution cost, never the
answer; failed compression falls back to the full row sort. The 0.7 encoded-key
join route also reuses this grouping kernel for groups/ranks; its final
duplicate row order is supplied by the separate generic-sort port below.
Run-boundary, merging, mixed-key, shuffled, extrema and layout cases have
59 focused differential tests; the argument is not a compiler or binding proof.

For unique joins, the original signed-int64 kernel or stable grouping of
concatenated encoded tuples supplies matching/missing row indexers in ascending
key order. Empty matches produce an empty result. Missing sides have a boolean
mask and a safe placeholder row index. Linear duplicates require the separate
[Rust ordering port](../rust/src/table_duplicates.rs): complete-key ranks supply
comparison results, but sorting starts from the original left-then-right
identity permutation. It reproduces NumPy's **generic structured-array**
quicksort/introsort, including insertion and heapsort branches, followed by
Astropy's per-side scan and left-major output order. Numeric/SIMD `argsort` of
the ranks would have different tie order and is not substituted.

The [pinned source audit and surrogate evidence](prototypes/duplicate-join-design/README.md)
retain the upstream sources/licenses and dispatch argument:
[NumPy generic quicksort](https://github.com/numpy/numpy/blob/afcbc6d21a88a7b59c5bfe115198e24ed51b3dae/numpy/_core/src/npysort/quicksort_generic.cpp#L201-L303)
and [Astropy key sorting](https://github.com/astropy/astropy/blob/8b9b5cb9eefc8b6f3821fa09189eadeb5e749947/astropy/table/operations.py#L1048-L1108).
Order-preserving ranks give the same comparison sign for the admitted primitive
tuples; this explains the port's control-flow correspondence. It does not prove
compiled equivalence, every allocation failure, arbitrary comparison callbacks
or future dependency versions. Public and private differential tests check
the actual indexers and row order against the pinned reference.

Python constructs results using Astropy's metadata and column helpers, following
the construction portion of its BSD-licensed `table.operations._join`. This
depends on **private Astropy 7.2 APIs**; future versions require revalidation.
For named aliases, original `_join_keys_left_right` runs exactly once after
any keep-order marker insertion. Unsupported prepared matching continues through
the original sorter/Cython indexer, without repeating public preparation.
Output names/descriptors validate before reference Cartesian allocation.
The original key columns, masks, units and metadata use reference construction.

Metadata-copy callbacks can observe temporary markers, fake-key-table lifetimes
and lazy caches. Native construction keeps the reference marker/copy/sort/cleanup/
table-metadata order, including failure cleanup. Eligibility and encoded-key
allocation read row counts without materializing `_first_colname`; the later
reference-stage length reads still create it. In particular, named-key
preparation and grouped/unique metadata copies must precede the original input
length cache, while shared-key joins validate keys before reading both lengths.
The [44 fresh-cache regressions](../tests/test_table_lazy_cache.py) cover these
transitions at tiny and actual-threshold sizes, signed and unsigned key paths,
reference fallbacks and copy/validation failures. Ordinary constructors are used
without pre-reading lengths or deleting caches. Lazy state may change as in
Astropy; this is not an input-state-immutability or atomicity promise.

Differential tests compare exact values, key/row order, dtype and byte order,
column classes, units, masks and underlying masked values, nested metadata,
formats/descriptions, group keys and indices, group aggregation/slicing,
mutation behavior, warnings and exception class/message. Property-based cases
exercise duplicate groups and unique-ID joins. Multi-key cases cover key
priority, stable ties, mixed signed/unsigned/boolean widths, full-width uint64,
endian/layout variants and `unique` first/last/none selection. Boundary tests
include integer extrema, empty/one-row inputs, zero matches and duplicate
cartesian products.
Native alignment checks run before creating Rust slices, and native code owns
snapshots before releasing the GIL. Inputs and their metadata must remain stable
for the whole public operation: output construction reads original tables after
detached indexing. Rust ownership does not provide an atomic table snapshot.

The working source [corrects group-index backing storage](parity-audits/group-index-storage08/README.md)
to match the reference NumPy base array, view flags, base mutations and resize
failure on the tested profiles. This requires an additional boundary-buffer
copy; historical timings retain the earlier implementation.

## Class and serialization limits

Public rastropy Table/QTable are Astropy subclasses, so class identity and
`__module__` differ from the reference classes. `isinstance` against Astropy
classes works; rastropy QTable also inherits rastropy Table. Functions accepting
original Astropy tables preserve the reference output class. Canonical deep
imports from `rastropy.table.table` expose the same local Table/QTable classes
as the package; `rastropy.table.operations` exposes its local join/unique.
Other names forward to original Astropy objects. The local shim modules and
local classes remain distinct from Astropy's, an explicit identity gap.

Inherited serialization uses reference facilities. Pickle preserves the rastropy
container subclass and column/table data and metadata, but **group state is
lost on pickle restore**, just as with Astropy's own Table serialization.
ECSV reading through rastropy Table restores the requested rastropy class.
File-format-specific restoration beyond tested ECSV is not proved; formats
may preserve a smaller metadata/dtype domain according to Astropy's rules.

## Calibration and dispatch

Historical single-int64 reference profiling on this environment, 100,000 randomly permuted
int64 IDs in three-column catalogs, found grouping at roughly 0.12 s,
uniqueness at 0.11 s and joining two catalogs at 0.36 s. About 0.10 s of grouping
and 0.25 s of joining was structured-array argsort. These are exploratory
profiles, not repeated benchmark speedup evidence. Native thresholds must be
validated with paired measurements before broad performance claims. Preliminary
threshold calibration before the constant-byte optimization, with alternating
reference/candidate calls, observed grouping/uniqueness/join median ratios of
3.8×/3.8×/6.4× at 4,096 rows and 7.6×/7.6×/10.5× at 100,000 rows (five rounds).
At one million rows, three rounds observed 3.8×/3.1×/3.9×. These measurements
justify the existing single-int64 dispatch thresholds; they lack the full harness
confidence/noise controls and are not publication-grade speed claims. Final
benchmark artifacts should measure the optimized source revision. Wide tables
may spend most time copying payload columns, limiting the indexing speedup.
These historical profiles do not validate performance for the expanded 0.5
multi-key or narrow/unsigned-key domain.

`use_backend('astropy')` disables native indexing. `capture_dispatch()` records
`table.group_by`, `table.unique` and `table.join` with accepted backend/reason.
Unsupported duplicate joins may attempt grouping/order checks before reference
matching; those probes are part of the public operation. No result or index
cache is retained. Dispatch records the selected matcher, not every validation
or reference construction step.

The 0.5 multi-key extension makes the observed all-band photometry catalog's
source/band grouping eligible for native indexing. Its grouped payload reductions
retain their separate dtype/mask/partition guards. Measurements are retained
in [the multi-key experiment](benchmarks/multikey/results.md); earlier
all-band reports retain their original reference-grouping route and source
revision. No new speedup follows from dispatch eligibility alone.

The table and native-buffer suites cover constant-byte pass omission,
Table/QTable pickle/ECSV restoration, multi-key differential/state behavior and
private binding guards. Alignment tests preserve the accepted dtype, so dtype
rejection cannot masquerade as alignment validation. Read-only snapshots remain
unmodified. These checked cases are empirical evidence, not exhaustive
equivalence, a machine proof or astronomy-population coverage.

Frozen 0.6 joins retain known ordered-metadata and reflective-info gaps; see the
[historical counterexamples](parity.md#historical-join-gaps-and-07-state-validation).
The 0.7 tree integrates the earlier
[multi-key](prototypes/catalog-joins/README.md) and
[named-key](prototypes/alias-joins/README.md) prototypes, plus guarded linear
duplicate ordering and the fresh-cache correction. Archived prototype counts,
sources and native binaries identify those historical experiments. Current
tests are in [shared-key joins](../tests/test_multikey_join.py),
[named-key joins](../tests/test_join_alias_keys.py),
[native duplicate ordering](../tests/test_table_ranked_native.py),
[info guards](../tests/test_join_info.py) and
[cache state](../tests/test_table_lazy_cache.py).
These checks establish bounded empirical agreement, not exhaustive domain
equivalence or 0.7 timing/final-wheel validation.

The [medium admission](prototypes/alias-joins-medium/README.md) checks five
prepared synthetic cases at 100,000 rows per side. Independent primitive-tuple
uniqueness and overlap checks establish a linear output bound before either
join; all produce the expected 150,000 rows with exact outputs and the declared
input-state subset preserved. Reference matching uses the original Astropy
sorter/Cython indexer and emits no Rust dispatch, as does the NumPy control;
candidate matching records Rust. Inputs are the same hybrid Table class for
all three paths. Whole-worker peaks of 158–189 MiB include all three calls and
setup, so they do not compare backend memory. No performance measurement or
larger-tier admission follows from these checks.
