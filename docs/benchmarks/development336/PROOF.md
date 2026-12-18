# Position lists and indexed slicing

## Contract

Call `table[positions]` inside `rastropy.accelerate_indexed_slicing()`.
Astropy's original `Table.__getitem__` handles column names, scalars,
tuples and empty inputs first. The [public scope](../../../src/rastropy/_index_scope.py)
temporarily owns `Table._new_from_slice` and `SlicedIndex.replace_rows`.
The array-only option `lists=False` and the internal time-series caller
own just the second binding.

The reference is Astropy 7.2.4. This scope checks pinned sources, native
bindings, the numerical environment and an uninstrumented main-thread
CPython 3.12 on Linux with NumPy 2.5.5. Unsupported runtimes are passive.
The guard applies to the current context. Calls after exit or from
another thread use the original code. The scope is single-use. An
already active owner prevents a second installation. Reflection can see
the temporary change.

## Accepted list inputs

* An exact Python list of 128 through four million Python integers or
  native NumPy intp scalars. Mixtures of those two classes are allowed.
  Values must be nonnegative and strictly below the table length, which
  may be at most ten million. Boolean, integer subclass, oversized,
  negative, out-of-range and foreign elements delegate. No user-defined
  conversion is invoked to test eligibility.
* Ordinary Table or QTable instances, including the two local classes,
  with standard column storage, no units, plain metadata, default
  index copying and matching column lengths. Columns must be ordinary
  unmasked numeric, Boolean or fixed-width text columns. There is no
  requirement that payloads be native endian or contiguous.
* For indexed inputs, require ordinary full unfrozen sorted indices,
  aligned native intp labels, at least 256 index rows and no more
  requests than labels. Astropy still decides between recreating an
  index and relabeling a copy. The latter requires a permutation of row
  labels, distinct positions and the native workspace budget of 128 MiB.
  If those additional conditions fail, the original relabeler runs on
  the normalized array. In particular it retains the last request
  position for each repeated row. Some resulting indices can have fewer
  labels than the selected table has rows. The `table.gather` dispatch
  signal covers conversion only. Check the slicing owner's `accepted`
  count to distinguish native relabeling.

## Conditional argument

Assume stable objects, normal unmodified bindings, no concurrent
mutation or observably reentrant code and adequate memory. Assume
NumPy's ordinary advanced indexing on these columns interprets a list
of admitted integers exactly like a vector of the same intp values.
Assume both selections produce independent copies with the same shape,
strides and flags. These are version-specific dependencies checked by
tests. The solver does not establish them.

1. [Rust](../../../rust/src/index_dense.rs) checks the exact scalar
   classes, extracts each value and bounds it. It appends in input order
   and discards any incomplete buffer before handing control back.
   The accepted vector and list therefore select the same rows of every
   column. A repeated input position gives the same repeated payload.
2. [Table slicing](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/table.py#L1525-L1569)
   still slices each real Column and runs Astropy's metadata handling,
   parent reassignment and index bookkeeping. The vector has the same
   length as the list and is never a Boolean mask. The 60% test in
   [slice_indices](https://github.com/astropy/astropy/blob/v7.2.4/astropy/utils/data_info.py#L651-L697)
   therefore selects the same branch. Small selections retain Astropy's
   rebuilding behavior. Deep copies retain the original Index column
   links, including their behavior on later writes.
3. For a full, unfrozen SlicedIndex, original coordinates are identical
   to requested positions. For distinct positions, the reference
   dictionary maps each requested old row to its unique new row.
   The dense inverse starts at −1 and stores that same number at each
   old row. Scanning a permutation of labels encounters every requested
   label once in key order. The keep mask and emitted labels therefore
   match [SortedArray.replace_rows](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/sorted_array.py#L276-L298).
   Both paths slice the same key table first and publish a fresh owning
   native row array second. No cache survives the call.

## Evidence and remaining gaps

[Eight solver checks](prove.py) establish nonnegative signed conversion,
the allocation bound, two position-vector induction steps, two inverse
updates, inverse injectivity under the stated relation and the retained
label bound. They check mathematical expressions, without proving the
compiled implementation.

```sh
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python docs/benchmarks/development336/prove.py
uv run --locked python -m pytest -q tests/test_index_relabel.py tests/test_index_callback_guards.py
```

The [differential tests](../../../tests/test_index_relabel.py) compare
classes, shapes, bytes, index labels, parent links, column copies, nested
metadata aliases, queries and mutations. They cover 127 and 128 entries,
both sides of the rebuilding threshold, repeated positions, several
index configurations, scalar and list failures, warning order, custom
methods, other contexts and cleanup. The installed Astropy index suite
and related table tests selected with `-k "index or slice or rows or getitem"`
passed 598 tests with and without the scope. They recorded no list
conversions, so they support fallback compatibility only.

The [file study](REPORT.md) compares position, column, index and FITS
digests at all three sizes. These data provide empirical validation.
Unverified cases include arbitrary subclass callbacks and monkeypatches,
memory exhaustion, corrupt indices, traceback frames, asynchronous
mutation, compiler correctness and equivalence on every supported value.
