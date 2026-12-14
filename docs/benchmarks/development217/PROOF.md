# Fixed-width reads and their proof obligations

The reference is Astropy **7.2.4** with NumPy **2.5.5**. See the
[reader and converters](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/ascii/core.py),
[fixed-width splitter](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/ascii/fixedwidth.py),
[local read descriptor](../../../src/rastropy/table/_fixed_width.py)
and [native code](../../../rust/src/fixed_width.rs).
The [public contract](../../table.md#reading-fixed-width-catalogs) includes
the version, format, class, input, resource and customization guards.

## Conditional arguments

The following are source-level arguments about individual steps. They assume
the standard registered reader and splitter, immutable built-in input strings,
stable standard converters, no reentrant mutation and enough memory.

1. **Slicing.** Astropy has already selected the lines and converted header
   positions to half-open offsets. Let a retained row have length n and offsets
   a, b ≥ 0. Define e = min(n, b) or n for an open end. Python returns the
   interval [min(a, e), e). Every admitted character occupies exactly one
   byte. The Rust implementation uses exactly these bounds. This includes
   reversed and truncated slices. On ASCII, Python whitespace consists of
   codes 9–13 and 28–32. Removing the maximal such prefix and suffix therefore
   gives the same string, including the all-whitespace case. The tests exhaust
   all 128 byte values at both ends and a finite grid of offsets.
2. **Projection.** A standard fixed-width splitter emits exactly one field for
   each header column, even on a short row. Its field at row i, column j
   depends only on the row and that column's bounds. With unique final names,
   membership after intersection with the include set and subtraction of the
   exclude set is identical to the local predicate. The code uses Astropy's
   name deduplication or a checked explicit name list. Iterating retained
   columns in header order and rows in input order therefore gives the same
   retained sequences as splitting all fields and then transposing. Astropy
   still performs the actual rename, removal, mask and output steps. The
   discarded sequences cannot influence retained values through these standard
   per-column converters. Custom conversion or splitting bypasses this route.
3. **Integers.** For the admitted nonempty, signed or unsigned ASCII decimal
   digit strings of at most 32 bytes that fit i64, decimal place values and
   the sign determine a unique integer. Rust's checked i64 parse and the
   standard NumPy int64 converter agree under their usual base-ten contracts.
   On a parse failure before encountering a decimal point the entire column
   returns to Astropy, preserving overflow warnings and possible string
   promotion. The signed minimum and maximum are tested, along with neighbors.
4. **No partial installation on numeric decline.** No numeric buffer is
   installed before the whole column succeeds. A decimal point causes the
   complete column to be reparsed as floats, preserving an earlier negative
   zero. A blank or another unsupported token returns the complete string
   sequence to Astropy. Direct numeric columns have no empty fields, the only
   default fill token in the three untyped formats. Typed CDS and MRT readers
   keep all original conversions. User-supplied fill rules bypass the hook.
5. **Ownership.** Each pinned row is an exact immutable Python string with a
   strong owner for the duration of the native call. Parsing off the GIL uses
   only this storage. Returned arrays own separate vectors, with Astropy
   constructing public columns as usual. The splitter creates no reusable result
   cache. The Table subclass conversion can introduce a mask view. For these
   standard reads the adapter restores owned one-dimensional masks to ordinary
   Table columns. A QTable keeps the view that its reference conversion makes. The registry and Astropy classes are unchanged.

## Empirical checks

[The tests](../../../tests/test_fixed_width.py) compare Astropy and the
corresponding Rastropy subclass on successful and failed calls. They check
column order and classes, dtype, shape, strides, ownership and writeability of arrays and masks, units,
descriptions, format, metadata, raw values including masked cells, masks,
fill values, repeated read independence, stream position and closure, warning
categories and messages, exception types and messages, and the public read
trace apart from elapsed time. There are also controls for registered reader
replacement, class inheritance, disable switches, converter replacement,
file paths, gzip and Unicode. A selected CDS projection with a missing numeric
field raises the same conversion error in both implementations. Changing the
upstream mask semantics would violate this contract.

[Random trials](differential.py) exercise a second deterministic input set.
The [audit](verify.py) replays stored output evidence, including a separate
field-by-field check of the real catalog. The whole calculation compares
both ordered index arrays, both separations and both selected lists exactly.
Planck18 angular radii have a relative tolerance of 2 × 10⁻¹¹ with zero
absolute allowance. This tolerance does not apply to any reader output.

## Open obligations

* Exact equivalence between Rust decimal parsing and NumPy floating conversion
  for every admitted string remains unproved. Round-to-nearest is required.
  Exact byte checks include signed zero and sampled difficult rounding cases.
  CPU floating-point flags, floating traps, private reader objects and
  allocation addresses are outside these checks.
* A local `Table` or `QTable` remains a subclass with a distinct Python type.
  The descriptor has its own class. Completed traces remove the per-call
  splitter keyword. The process-global upstream trace may differ during a
  read, under concurrent access or on a custom hook. Exhaustive equivalence
  of arbitrary plugin behavior, malformed headers, operating-system failures,
  memory exhaustion, localization and all error text remains open.
* Accelerated reads use guarded delegation inside an Astropy installation.
  No conclusions about other Astropy or NumPy builds, arbitrary ABI profiles,
  every source-pair decision near an aperture boundary or population-wide
  workflow coverage follow from this sample.
