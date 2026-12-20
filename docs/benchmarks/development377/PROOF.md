# Preserving missing values on FITS table reads

`with rt.accelerate_fits_tables(masks=True):` leaves the call to
`Table.read` or `QTable.read` in place. The [default reader](../development349/PROOF.md)
can suppress all invalid-value checks for some complete tables. The new
option supplies just the floating and complex NaN tests, including
columns with both measured and missing values. The table writer keeps
its existing [separate conditions](../development346/PROOF.md).

## What each library does

[Astropy 7.2.4](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/connect.py#L178-L342)
opens the HDUs, selects a binary table and visits each field. For
inexact columns it uses `np.isnan(arr)` to construct a mask. If
`np.any(mask)` is false, it creates an ordinary `Column`. Otherwise
it constructs a `MaskedColumn` with a NaN fill value.

The [opt-in wrapper](../../../src/rastropy/_fits_valid.py) intercepts
the recursive call on the reader’s own HDU list. [Rust](../../../rust/src/fits_masks.rs)
scans complete rows in tiles, aiming for 32 KiB at a time, and builds
a packed bitmap only for fields with NaNs. [Python](../../../src/rastropy/_fits_masks.py)
executes the installed reader’s code object with a private copy of its
globals. Only its local `np.isnan` lookup changes. The public NumPy
function stays in place. For each exact original field view, the lookup
returns the unpacked boolean mask or `False`. In the latter case the
only consumer is `np.any`, which takes the same unmasked branch. Different
addresses, dtypes, dimensions or strides use the original NumPy test.

Astropy handles the other branches, including blank text, integer
`TNULL` masks and fill values, bit and logical arrays, units, table
metadata, column construction and file close. A text comparison on
a FITS character array can behave differently from an equality test
on a plain byte array. A declared integer null can require a
`MaskedColumn` even when every element is valid. We preserve both.

## Preconditions

* Use the [qualified runtime](../../../src/rastropy/_fits_getval.py) with
  unmodified Astropy 7.2.4 on little-endian Linux and CPython with
  the GIL. The tested pairs are Python 3.11 with NumPy 2.4.6 and
  Python 3.12 or 3.13 with NumPy 2.5.5. The reader checks source file
  hashes for `connect`, `fitsrec` and `column`, plus function identities.
  Dispatch needs a live main-thread context, no active tracing or
  profiling hook and an enabled backend. The option requires a Python
  `bool`. It defaults to `False`.
* Use an ordinary path or supported file object with the default
  `memmap=False`, `mask_invalid=True` and `character_as_bytes=True`.
  No whitespace stripping, native mixin request or explicit fsspec
  options. Pass one primary HDU followed by 1–127 binary tables.
  For multiple tables require an explicit positive extension index
  or a simple uppercase ASCII name. Resolve names with Astropy’s
  `HDUList.index_of`. Caller-owned HDUs and ambiguous implicit
  selections use the stock reader.
* Use 4,096 or more packed, contiguous rows and at most 3 GiB of
  record data. Require 1–256 fixed-width columns of 1–4,096 bytes
  each, in order without gaps. Accept ordinary `B I J K E D C M A L X`
  formats with at least one real or complex field. Allow scalar or
  one-dimensional numeric vectors, including a matching single `TDIM`
  length. Integer null markers are allowed. Reject scaling, heaps,
  objects and previously converted fields.
* Assume stable data and standard bindings and configuration throughout
  a read, sufficient memory, ordinary IEEE-754 semantics, and no user
  hooks that mutate arrays or inspect private frames. A different
  context can still encounter the temporary wrapper. It delegates
  outside the active context and the original binding is restored on
  exit unless another owner replaced it.

## What is proved

Clear the sign bit of a binary32 or binary64 representation. The
remaining unsigned integer exceeds the positive infinity encoding
exactly when all exponent bits are set and at least one fractional
bit is nonzero. That condition recognizes both quiet and signaling
NaNs at either sign. Positive and negative infinity are valid values.
For a complex element the mask is the logical OR over its components.

For a repeat count `k` the zero-based index of element `j` in row `r`
is `r*k+j`. A set bit has byte index `index//8` and bit position
`7-index%8`. A new bitmap starts at zero. Each write sets just its
own position. A tile holds whole rows and its row index includes the
number of rows already scanned. The last tile can be shorter.

The [22 Z3 checks](prove.py) cover both IEEE widths and complex pairs,
bounded element indices and row transitions, bitmap extents and
individual bit writes, and row, tile and element offsets under the
given size bounds. Each requires satisfiable assumptions and an
unsatisfiable negated claim. These are **model results**. Correct
field descriptions, coverage of the loop, zero initialization,
actual byte order, NumPy’s mask consumption and execution of the
Python and Rust programs remain implementation obligations.

## What was checked empirically

* [Native tests](../../../rust/src/fits_masks.rs) vary all leading
  16-bit patterns with selected suffixes, exercise adjacent tiles,
  mixed columns and padding, and reject malformed or overlapping layouts.
* [Differential tests](../../../tests/test_fits_masks.py) compare bytes
  behind masks, layout, valid and missing values, warning types and
  messages, metadata, edits, slicing, index updates, output files,
  stream state, exceptions and restoration. They include 96 generated
  raw layouts, signed NaN payloads, complex arrays, widths and row
  thresholds, text, bits, integer null markers, duplicate names, unsupported
  options, foreign bindings and disabled backends.
* The [installed Astropy replay](upstream.py) on CPython 3.12 had
  566 passes, 11 skips and two deselections in each arm. No call took
  the Rust route. This tests coexistence with the wrapper.
* The [eight catalog cases](METHOD.md) combine an [independent parser](oracle.py)
  with an [Astropy-only recording](observed.py). A separate
  [audit](field_check.py) matched each of the 310 eligible field views.
  It found 84,243 missing floating-point elements in 22 fields and
  kept the other 288 columns unmasked. The small DESI fiber table delegated.
  The 16,384-row sample is part of the full DR12 input.

This evidence does not establish equivalence on every legal FITS file.
Unusual metadata, untested combinations of contexts, concurrent
modifications, hostile callbacks, tracebacks and resource exhaustion
remain outside the claim. A source digest alone cannot establish that
every live Python binding still has stock behavior.

## Reproduce

```bash
uv sync --locked --python 3.12
export PYTHONPATH="$PWD/src:$PWD" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
study=docs/benchmarks/development377
uv run --locked --no-sync python -B -m pytest -q tests/test_fits_masks.py
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
out=$(mktemp -d)
for arm in stock scope; do
  uv run --locked --no-sync python -B "$study/upstream.py" "$arm" "$out/$arm.json"
done
cmp "$out/stock.json" "$out/scope.json"
```

[Full catalog and map comparison](METHOD.md#reproduce)
