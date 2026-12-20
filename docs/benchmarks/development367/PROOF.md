# Column values, ownership and record lifetimes

[How to use the constructor](../../table.md#copying-columns-from-structured-arrays) ·
[FITS close](../../fits-columns.md#keeping-columns-after-a-fits-file-closes) ·
[Rust gather](../../../rust/src/hstack.rs#L128)

## Where the behavior comes from

[Astropy’s guide](https://docs.astropy.org/en/stable/table/construct_table.html)
explains structured input and when a table shares storage. The implementation
compared here is **Astropy 7.2.4**. For an ordinary structured record,
[Table](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/table.py#L1441-L1453)
resolves names, reads the fields in order and sends the resulting list to
[its column constructor](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/table.py#L1263-L1280).
With the default `copy=True`, an ordinary field gets an independent
[NumPy owner](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/column.py#L504-L566).
The table keeps column views over those owners. The code that loads
[FITS records](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/fitsrec.py)
may scale numbers, unpack logical fields or decode and cache text.

[Rastropy’s constructor](../../../src/rastropy/table/_records.py) retains
the name and field access order. It checks the **resolved arrays**, including
shape, dtype and strides. Each field gets a private C-order allocation.
After a successful gather, the inner list constructor can use `copy=False`
because the new owners have already been copied. The outer `copy` argument
is unchanged, including for metadata handling. The optional
[ASCII decoder](../../fits-text.md) has separate conditions and tests.
The public scope keeps the original Table or QTable class. The local
`rastropy.table` classes remain subclasses and have distinct type and
serialization identities.

A different call, [FITS close](../../../src/rastropy/_fits_detach.py),
uses the same gather for raw column arrays. The file, record and column
lifetimes still follow [Astropy’s finalizer](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/fitsrec.py#L654-L665).
The [previous lifetime argument](../development364/PROOF.md) still applies.
This version changes the limits on total bytes and cell width, the order
of private copies and the number of rows per tile. A retained input record
or a surviving view can defer finalization. Closing a file never forces
early copies or invalidates an existing view.

## Supported domain

Use synchronous, main-thread code with ordinary local files and a stable
Python process. These paths check little-endian 64-bit CPython 3.12,
Astropy 7.2.4, NumPy 2.5.5, the native built-in, source digests and
selected live bindings. Validation was on Linux x86-64.

* The record has 16,384 to 2²⁴ rows, 8 to 4,096 fields, 1 to 65,536 bytes
  per row and 1 MiB to 3 GiB total. Each gathered scalar or contiguous
  vector occupies 1 to 512 bytes. Positive row strides cover the entire
  cell and are at most 65,536 bytes. Output bytes across all fields are
  also capped at 3 GiB. Both the input and the output can be resident
  together, with extra space for any decoded or converted arrays.
* The constructor accepts an exact one-dimensional C-contiguous structured
  `ndarray`, `recarray` or `FITS_rec`, no object storage or dtype metadata,
  an unmasked Table or QTable, `copy=True` and inferred dtypes. At least
  four fields must be strided. Resolved storage consists of plain arrays
  of kind `biufcSU` or Astropy’s ordinary NumPy text arrays with no
  additional instance attributes. Custom mixin handlers for these inputs
  disable the shortcut. Masks, object columns, higher-dimensional cells,
  requested casts and `copy=False` remain with Astropy.
* Closing a mapping requires a read-only or deny-write binary table,
  original cached column definitions held by the HDU, every reachable
  column accounted for, and plain directly stored arrays of kind `biufcS`
  covering the record payload in aggregate. No array weakref callbacks
  or parent resolution are admitted. The copy preserves the **stored**
  endian and text representation, which can differ from the value read
  through `data[name]`.
* Unsupported input before field access goes to the original implementation.
  After field access the constructor uses the original list path on the
  already resolved fields if allocation or layout validation fails. A
  failed private gather publishes no arrays. Failures reading a field,
  converting a column or applying metadata propagate once. FITS close
  delegates to the original finalizer on a preparation exception. The
  normal close method still determines whether the file is released.

## Conditional proof

[The Z3 script](prove.py) checks 25 statements. It first establishes a
witness for the premises of each statement and then checks that its
negation is unsatisfiable. For row `i`, cell width `w`, row stride `s`
and byte `b`, the required source offset is `i*s+b` and its destination
is `i*w+b`. These expressions cover unaligned numeric fields, text,
padding inside fixed cells and vectors flattened in C order.

1. The integer model bounds both offsets and the last accessed byte.
   The dense case permits one whole-buffer copy. A write extends an
   equal byte prefix. Checked arithmetic in Rust additionally rejects
   wrapped pointer ends, invalid strides and excessive total bytes.
2. The [interval sweep](../development362/prove.py) permits overlapping
   reads and excludes all aliases involving a write. Swapping two
   independent byte transfers preserves their results. By repeated
   adjacent swaps, sorting private reader/writer pairs by source address
   therefore preserves the output.
3. The step is the integer quotient of 524,288 by the largest row
   stride, clamped to 64 through 256. Integer quotient and remainder
   assign each row to exactly one full or final short tile. The original
   horizontal-stack entry point retains its earlier 64-row step, 256-byte
   cells and 2 GiB ceiling.
4. The [owner and publication model](../development364/prove.py) checks
   that weak targeting leaves the original release point unchanged and
   that replacing one column link preserves other links and external
   references to the original array.

The argument assumes valid bounded NumPy storage, stable owners, accurate
shape and stride descriptors, unmodified dependencies, ordinary array
copies, synchronous execution, no user callbacks or concurrent mutation
during transfer and enough memory. It does not verify Rust compilation,
unsafe pointer provenance, Python reference counting, arbitrary third-party
descriptors or every possible NumPy or FITS conversion.

## Empirical checks and open limits

* [Differential tests](../../../tests/test_table_records.py) compare values,
  raw bytes, flags, base chains, pickles after readback, unit assignment,
  detached metadata, parent links, lazy FITS caches, edits, exact exception
  classes and messages, warnings, stale bindings and dispatch. They include
  overlapping reads, unordered fields, injected preparation failures,
  copy-free views and scoped, local, command-line and disabled execution.
  [Close tests](../../../tests/test_fits_detach.py) check lifetime, file
  contents, retained arrays and a second close. [Native tests](../../../tests/test_hstack.py)
  compare both entry points and ensure malformed layouts cannot partially
  write an earlier target.
* [Nine size checks](screen.py) compare Astropy with Rust or fallback on
  both sides of each upper limit, including **16,777,216 rows** and
  **4,096 fields** in separate cases. The 3 GiB case uses virtual row
  padding and eight one-byte fields. Its actual result is only 384 KiB.
  Dense high-volume behavior needs separate evidence from survey files.
* [Installed Astropy tests](upstream.py) matched all recorded setup,
  call and teardown outcomes locally. The table suite had 2,322 passes,
  178 skips, 14 expected failures and two deselections per arm. Seven
  FITS suites had 521 passes, 11 skips and two deselections per arm.
  These small fixtures delegated throughout. Their evidence is for
  compatibility with the wrappers in place.
* Field state and failure parity are empirical. Memory addresses,
  traceback frames, introspection of temporary hooks, asynchronous
  exceptions, allocation exhaustion, forged array views and interpreter
  teardown are outside the claim. No measurement here establishes a
  population-wide speedup or an independent implementation of Astropy.
