# Direct Table.loc selection

## Contract

The reference is Astropy 7.2.4. Begin with an indexed Astropy Table.
Call `table.loc[keys]` with `accelerate_index_lookup()` and
`accelerate_indexed_slicing()` both active. Either nesting order works.
Both scopes are opt-in. The [lookup scope](../../../src/rastropy/table/_lookup.py)
temporarily replaces the Astropy TableLoc list helper and, by default,
its read method. It restores only bindings it still owns. The
[slicing scope](../../../src/rastropy/_index_scope.py) owns the table
slice and index relabel methods. Other contexts and threads cannot use
the direct path. Reflection can observe the class changes.

- The direct route requires a standard TableLoc reading an exact Astropy
  Table through a nonempty batch. The [integer](../development258/PROOF.md)
  or [ASCII](../development345/PROOF.md) lookup must succeed. The lookup
  accepts qualifying lists, ordinary arrays or Columns from 32 to
  2,000,000 requests. The vector must be a contiguous aligned native intp
  array with 128–4,000,000 in-range nonnegative positions. For indexed
  columns there can be no more positions than labels.
- Require the [list slicing contract](../development336/PROOF.md), including
  ordinary unmasked, unitless Columns, plain metadata, default copying,
  equal column lengths, supported full unfrozen sorted indexes, the
  pinned 64-bit Linux CPython 3.12 runtime, NumPy 2.5.5 and intact
  bindings. Reject an instance override of `_new_from_slice`. Check the
  first validated column length directly. Calling `len(table)` would
  populate Astropy's lazy `_first_colname` cache on the source table.
- With `direct=False`, the earlier list path remains active. With
  `lists=False`, the slicing scope declines direct transfer. Packing
  records is a [separate decision](../development347/PROOF.md).
  `loc_indices`, assignment, scalar keys, key ranges, empty keys,
  subclasses, mixins and Time queries retain their existing routes.
  The `table.index_lookup.rows | rust | array` event and the
  `direct_gathers` owner count identify transfer. Other optimizations
  can still run if transfer declines.

## Conditional equivalence

Assume valid NumPy storage, unmodified dependencies, ordinary stable
objects, sufficient memory, and no concurrent mutation, instrumentation
or reentrant callbacks. Assume the existing lookup yields the same vector
of matching row labels in request order as Astropy, including repeated
keys and all rows within each key. The earlier lookup and slicing
arguments are prerequisites of this one.

1. For a nonempty sequence, Astropy's
   [read method](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/index.py#L1209-L1256)
   always selects with the full list. Even a sequence with exactly one
   match returns a table. The wrapper uses the same key resolver and
   original list helper when the native lookup declines. In particular
   a missing key is retried by Astropy as part of the entire request.
2. For a successful vector V, Python's `list(V)` yields one NumPy
   scalar per element. The previous list conversion reads these in order
   without changing their value. The direct route checks the input and
   label domain before keeping V. By induction on the prefix length,
   the first k positions are identical for every k from zero to the
   length of V. No uniqueness or monotonicity assumption is needed.
3. Both paths now call the same Astropy table slicing logic with
   equivalent position values. Index rebuilding and the 60% threshold,
   dense relabeling, repeated labels, private result storage and FITS
   output use the same implementations. The earlier row vector is a
   temporary. The original list is never part of the public result.
   If an observable hook or unsupported layout precludes transfer, a
   successful lookup still materializes the list.

The shared [Rust Unicode change](../../../rust/src/index_lookup.rs)
narrows each little-endian code unit to its low byte and ORs the complete
units before admitting any result. An OR starts at zero and has a high
bit set if any operand has it. Thus the new loop accepts precisely the
ASCII units, including zero. Existing checks on internal and trailing
NULs still apply. The [Z3 model](prove.py) checks the fold step, low-byte
identity, signed label interpretation and size bounds, and the uniqueness
of the one- and five-band position formulas. These are proofs of arithmetic
claims under their stated assumptions. They do not verify the Rust compiler,
the NumPy C interface or Astropy itself.

## Evidence and unresolved cases

- [Rust tests](../../../rust/src/index_lookup.rs) include all supported
  dense widths, varying tail lengths and each forbidden high bit.
  [Differential tests](../../../tests/test_index_relabel.py) check both
  scope orders, array, list, Column and integer keys, one and five
  matches, the 128-row and 60% boundaries, warnings and missing-key
  errors, stale proxies, reassignment, freeze mode, callbacks, metadata
  aliasing, mutations, foreign replacements and restored bindings.
  They compare source and result state, NumPy scalar classes and byte
  contents. The lazy cache mismatch above was found by these tests.
- [Upstream replay](upstream.py) yielded the same setup, call and teardown
  outcomes in both modes for 565 Astropy tests. No direct transfers ran
  in this replay. The dedicated tests and real data cover that path.
- The [oracle](oracle.py) reads redshifts from the hash-checked original
  catalog with Python and sorts source row numbers stably. Each selected
  position is the object number multiplied by the band count plus the
  band offset. For the g-only file the offset is zero. The integer index
  has identity labels before selection. Its output labels invert the
  selection permutation. The [verifier](report.py) checks these digests
  and the archived name index, column and full FITS hashes for every
  visit. The [driver](measure.py) checks independent output storage,
  index state and restored bindings outside the timed region.
- Private object identities, cache contents across all possible prior
  mutations, precise reference lifetimes, tracebacks, exceptional
  allocation behavior and arbitrary extension code are not proven.
  These are dense all-hit queries on one schema. They do not establish
  the frequency or performance of other workloads.

## Match limit

The [boundary exercise](boundary.py) uses 10,000 synthetic target IDs
with 400 visits each, then adds one visit to the last target. Stock and
scoped runs use fresh processes. Their [recorded digests](boundaries.json)
agree on the input, selected rows, index keys and labels, and visit
permutation. At 4,000,000 matches the audit recorded Rust lookup,
direct transfer, packed copying and accepted index relabeling. At
4,000,001 matches the scope delegated to Astropy. The selected output
and index still matched. This is a correctness stress test with no
published timing. It does not count as additional observed photometry.

To rerun with the pinned environment and `PYTHONPATH` in the
[reproduction instructions](README.md#try-it-with-uv), use a machine
with enough space for Astropy's four-million-element list and index.

```sh
study=docs/benchmarks/development348
tmp=$(mktemp -d)
for n in 4000000 4000001
do
    for mode in stock direct
    do
        uv run --locked --no-sync python -B "$study/boundary.py" "$n" "$mode" "$tmp/$n-$mode.json"
    done
done
uv run --locked --no-sync python -B - "$study" "$tmp" <<'PY'
from pathlib import Path
import json, sys
study, tmp = map(Path, sys.argv[1:])
for n, modes in json.loads((study / "boundaries.json").read_text()).items():
    for mode, expected in modes.items():
        assert json.loads((tmp / f"{n}-{mode}.json").read_text()) == expected
PY
```
