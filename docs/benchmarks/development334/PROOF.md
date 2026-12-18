# Parity contract for Table construction from rows

## Scope and assumptions

The reference is [Astropy 7.2.4 Table](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/table.py#L711-L931)
with NumPy 2.5.5 on little-endian CPython 3.12. The measurements use
Linux x86-64. Keep the standard classes, registry and NumPy functions
unchanged. Use stable, valid inputs with no concurrent writes or
side-effecting hooks. Exclusive, synchronous use on the main thread
is required for the temporary scope. Access on other threads goes to
the original initializer. The local Rastropy classes support the same
row preparation without changing Astropy's classes globally.

[Python admission](../../../src/rastropy/table/_rows.py) checks the
runtime, selected method identities, mixin handlers, input container,
options and column layouts. [Rust](../../../rust/src/table_rows.rs)
checks every admitted record. The outer container is an exact list
or tuple of 128 through 4,000,000 rows, with 1 through 128 columns and
at most 32 million scalar cells. Use the inferred dtype. Supported
options include ordinary string names, metadata, Boolean copy,
copy_indices and masked settings. Leave units and descriptions out
of the constructor. The all-numeric benchmark uses seven columns.

* For indexed rows, every item is an exact Astropy Row referencing
  one Table or QTable. There are two ordinary instance attributes,
  the parent and an in-range nonnegative Python integer. A per-row
  keys override must cause fallback. Source columns are exact, unmasked
  one-dimensional Columns of equal length. Numeric kinds include Boolean,
  integer and float through eight bytes, and complex through sixteen.
  There is no dtype metadata. The guard checks the source on every call.
* Dictionary records must have identical ordered keys of exact string
  type. For sequences use the `rows=` keyword. All rows are plain tuples
  or lists of equal length. Positional input such as `Table([[1, 2], ...])`
  retains Astropy's column-oriented interpretation.
* Each scalar field has a single exact type. Rust builds numeric arrays
  for Python float, signed 64-bit representable int and bool. It returns
  lists of Python text or recognized NumPy scalar types to let Astropy
  infer string widths and scalar dtypes. Missing keys, mixed types, masks,
  array-valued fields, row subclasses and multiple parents delegate.
  Eligibility is conservative. An unsupported case can still work through
  Astropy.

## Why the results should agree

[Astropy collects row mappings](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/table.py#L1211-L1280)
by taking keys in first-seen order and then looking up every value. With
the same keys in every row there are no missing entries to fill or mask.
A table Row's [ordinary lookup](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/row.py#L51-L69)
is a scalar read from one column at its stored index. With fixed inputs,
repeated key discovery yields the same order. Gathering each column at
those indices in turn gives the same scalar sequence, including repeated
indices and negative strides. Scalar extraction from FITS data requires
native byte order. Boolean values require normalized bytes even when an
underlying true byte is 2 or 128. Earlier probes exposed this distinction.
Column metadata such as units and descriptions is absent from the scalar
sequence. The fast path discards it too.

For rectangular sequences, Python's transpose by zip maps row i, field j
to output column j at i. The Rust loop visits the same cells in that
order within each column. For the admitted Python numbers, NumPy infers
the matching dtype. The independent arrays have no alias to the input.
The reference [sequence conversion](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/column.py#L169-L299)
already creates fresh arrays for these cases. Both paths call the
original initializer once for the resulting columns. It handles table
type, name validation, metadata copying and masking. Without metadata
the fast path can hand off independent arrays directly. With metadata
the original copy option is preserved, including nested aliases.

On a failed guard the original inputs go to the reference. There is
no retry after a public initializer has begun. Its mutations, errors
and warnings remain visible. Scope exit resets context state and restores
the method only when it still owns that binding. No prepared data survive
a call as a cache.

## Proof and evidence

* [Seven solver checks](prove.py) establish the bounded, injective
  transpose address, duplicate-reference equality for a fixed array
  and stride, Boolean normalization, and reversibility of two-, four-
  and eight-byte component swaps. These are conditional mathematical
  facts. They assume valid buffers and the modeled indexing functions.
* [Differential tests](../../../tests/test_table_rows.py) compare
  classes, column order, bytes, strides, flags, base chains, masks,
  metadata ownership, parent references and behavior after mutation.
  Negative cases include sparse records, stale indices, overridden keys,
  invalid shapes, generators, exceptions and nested or disabled scopes.
  [Buffer tests](../../../tests/test_native_buffers.py) check array
  refusal, writable independent results and the native export inventory.
* The [initial](REPORT.md) and [four-host](RESULTS.md) experiments
  compare all observed columns, warning absence and whole FITS bytes.
  Dispatch tracing occurs in the separate unscored round only. The
  scoped upstream Astropy tests exercised compatibility on fallback.
  The differential tests explicitly require native dispatch on the
  pinned build.

The solver does not verify PyO3, compiler output, NumPy dtype inference,
the whole initializer or universal floating-point equivalence. Allocation
failure, implementation details of Python object dictionaries, asynchronous
access, traceback frames, introspection during patching, malformed objects,
unusual registry changes and arbitrary user callbacks remain outside the
claim. No equivalence or speed result transfers automatically to other
versions, arbitrary sets of row types or the full project mix.
