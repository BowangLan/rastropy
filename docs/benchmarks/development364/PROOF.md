# What happens to a column when a FITS file closes?

A caller can keep `hdu.columns[0]` and still read and change its array
after closing the file. In the qualified case, Astropy gives that column
an independent C-order array. Large wide tables make those copies costly.
The [scope](../../../src/rastropy/_fits_detach.py) keeps Astropy's file
handling and gathers the same bytes into new NumPy owners with
[one Rust call](../../../rust/src/hstack.rs). See the
[usage example](../../fits-columns.md#keeping-columns-after-a-fits-file-closes).

## Reference behavior and observables

1. [Astropy closes the HDU](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/hdu/base.py#L713-L719)
   and may remove its data reference. Keeping the record or a view can
   prolong its lifetime. See [Astropy's memory mapping guide](https://docs.astropy.org/en/stable/io/fits/index.html#working-with-large-files).
2. When Python actually finalizes a [FITS record](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/fitsrec.py#L624-L665),
   Astropy drops its column definitions and copies the arrays of surviving
   columns. [Column.array](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/column.py#L756-L861)
   can resolve either direct storage or a parent reference. This distinction
   matters to [column lifetimes](https://github.com/astropy/astropy/pull/4539).
3. The scope identifies a candidate through a weak reference. The normal
   Astropy close runs with a temporary finalizer that recognizes only this
   exact record. The HDU already holds every surviving column. If the record
   survives close, the original finalizer handles its eventual release.
4. For an admitted record the new arrays are private until the gather
   succeeds. The hook then deletes `data._coldefs` and assigns each
   `Column.array` using Astropy's setter. The original arrays held elsewhere
   remain valid and independent of the copies. Column names, units, formats
   and identities remain intact. Mutation of one retained array must leave
   the other owners and the on-disk file unchanged.

## Domain and failure contract

Use the explicit scope on the main thread in an exclusive, synchronous
process with ordinary valid local files. It checks CPython 3.12,
little-endian, NumPy 2.5.5, Astropy 7.2.4, four Astropy source hashes,
a native built-in and the relevant live bindings. Qualification here was
on Linux x86-64. Preserve the stock descriptors and file contents.

* Read-only or deny-write memory-mapped `BinTableHDU` with a loaded, exact
  one-dimensional, C-contiguous `FITS_rec` and the same cached `ColDefs`
  held by both HDU and record. The HDU list holds exactly the columns in
  the record's weak set. Reading `hdu.data` followed by `hdu.columns`
  establishes the tested state.
* 16,384 through 2²⁴ rows, 8 through 4,096 fields, 1 through 65,536 bytes
  per row, 1 through 512 MiB total. Exact NumPy arrays with direct storage,
  no parent resolution, no array weakref callbacks, no dtype metadata,
  kind in `biufcS`. Each scalar or contiguous vector occupies 1 through
  256 bytes, advances by the record stride and shares storage with the
  record. The total payload equals the record byte count. The gather
  copies storage, including endianness and padding inside fields. Conversion
  of logical or scaled values stays with Astropy.
* Failed admission uses normal Astropy behavior. If a catchable exception
  occurs in preparation, including a rejected native layout, the original
  finalizer sees unmodified columns. Normal close exceptions propagate.
  Hooks restore on ordinary and exceptional exits and leave third-party
  replacements intact. A dispatch tally counts completed table gathers.
  A missing entry can mean the record survived or the candidate was skipped.
* Assume honest array bounds and stable owners, sufficient memory for
  private buffers, ordinary attribute access and no outside mutation or
  re-entry during finalization. Do not use this in concurrent code or with
  callbacks that can observe intermediate state. Forged strides, descriptor
  edits, interpreter teardown, hard allocation failure, asynchronous
  exceptions during publication and exact allocation addresses, stack
  frames or introspection of temporary bindings are outside this contract.

## Conditional proofs

[prove.py](prove.py) checks 21 lemmas with Z3, including the
[shared interval and copy model](../development362/prove.py).
For row `i`, cell width `w`, row stride `s` and byte `b`, the required
source offset is `i*s+b` and the destination offset is `i*w+b`.
Flattening a vector gives that same mapping. The integer model establishes
bounds, disjoint write checks, unique coverage of rows in 64-row tiles,
and an induction step preserving an equal byte prefix. A private write
leaves distinct original bytes unchanged. Publishing an independent field
preserves all other slots, so distinct publications commute in this model.

The ownership lemmas assume CPython's ordinary reference-counting decision.
A weak target adds zero strong references. A separate HDU owner keeps
every validated column live after removal of the record's link. Updating
a column link leaves an independently held original identity available.
These small models assume the checked arrays and references actually
represent the modeled spans and owners. They do not verify the CPython
runtime, NumPy allocation and copy internals, file mapping behavior, the
Rust compiler or the implementation of either hook.

## Empirical checks and open questions

* [Focused tests](../../../tests/test_fits_detach.py) compare dtype,
  strides, flags, bit patterns, serialization, writes, warnings, file
  bytes, repeated close, retained arrays, delayed release, exception
  paths, boundaries, restoration, scope combinations and the CLI. They
  inject failures after private writes, and disable cyclic collection to
  catch retention by wrappers.
* [Generated storage test](screen.py) compares 64,494,989 bytes per path
  against independent raw offsets across 336 fields, 272,260 rows and
  16 layouts. It checks the actual Rust dispatch. Random bytes exercise
  storage representations only, including unusual float bit patterns.
* [Installed Astropy tests](upstream.py) compare seven FITS suites by
  test identity and outcome. Locally both arms had 521 passes, 11 skips,
  two deselections and four warnings. No table entered Rust there.
  These are transparency checks. The generated and focused tests supply
  native coverage. The entire cross product of valid FITS files,
  user references and memory conditions remains untested.

From a synced checkout with the release extension built, run

```sh
study=docs/benchmarks/development364
export PYTHONPATH="$PWD/src:$PWD" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
uv run --locked --no-sync python -m pytest -q tests/test_fits_detach.py
uv run --locked --no-sync python -B "$study/screen.py"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
out=$(mktemp -d)
for arm in stock scope; do
  uv run --locked --no-sync python -B "$study/upstream.py" "$arm" "$out/$arm.json"
done
cmp "$out/stock.json" "$out/scope.json"
```
