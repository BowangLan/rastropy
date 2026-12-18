# Scope and evidence for stable byte ordering

[Python dispatch](../../../src/rastropy/table/_order.py) ·
[Rust implementation](../../../rust/src/index_order.rs) ·
[Checked lemmas](prove.py) · [Measurement plan](METHOD.md)

## Domain and assumptions

The byte path requires the existing stable sort gate, including the main
thread, enabled acceleration, little-endian 64-bit indices, Astropy 7.2.4,
NumPy 2.4.6 or 2.5.5, and intact bindings. The input is an exact
one-dimensional Astropy Column of 4,096 through 32,000,000 elements
with fixed-width byte dtype S1 through S64. Its positive row stride
is at least the item size and at most 4,096 bytes. The column has
no existing index, unit, description, custom format, nonempty metadata
or dtype metadata. The original request must use a supported stable
keyword form. An unstable default, Unicode, negative strides and
unsupported cases continue through the existing implementation.
The local Table and QTable path has further checks on the parent
and sibling columns. The numeric gate still requires contiguity.

Assume valid NumPy storage and lifetimes, no concurrent mutation,
no replacement of guarded functions during the call and sufficient
memory. Assume NumPy's stable ordering of equal-width S fields is
unsigned lexicographic on all stored bytes, including bytes past
an embedded NUL. The Rust code compares byte slices of exactly that
width. This assumption is tested on the pinned build. Neither UTF-8
decoding nor locale collation enters the Rust comparison.

## What follows from the algorithm

For each source row i, the scratch prefix contains exactly the rows
0 through i−1 in stable order. This holds initially for the empty
prefix. Scanning backwards moves only strictly larger keys right by
one. The preceding keys are at most the inserted key. Every equal
key in the prefix stays before the new row. The shift mapping is
injective and covers all positions except the insertion point. The
result is the stable sorted permutation by induction on i.

At zero-based row i the sort declines if cumulative shifts would
exceed i + 64. Ties consume no shifts. Each row adds at most one
comparison that does not move a key, including the possible failing
comparison. For n rows, the attempt uses at most 2n + 63 key
comparisons, each reading at most 64 bytes per key. Exceeding the
budget discards the private permutation and reruns the original
stable sort on untouched keys. The byte view preserves field strides.
S1 uses a contiguous byte view or copy to normalize its singleton axis.
The output is an owning intp Column created by NumPy. The Rust function
checks alignment, dimensions, stride, span and overlap before writing.
Its private scratch output is unspecified on a budget decline.

The eight [Z3 checks](prove.py) verify the two directions of the
position mapping, old-row order, stop and shift inequalities, tie
order, a bound given the comparison accounting, and the offset
bound. They model integer ranks and indices. The induction argument,
representation assumptions and Rust/Python integration still require
review and tests.

## Empirical evidence and gaps

* The Rust unit tests exhaust lengths 1 through 9 over three padded
  keys with embedded zeros and high bytes (29,523 sequences). They
  exercise both sides of the work limit and a longer descending input.
* [Python differential tests](../../../tests/test_column_sort.py)
  compare output type, ownership, flags, strides, lazy state, ordering,
  warnings and exceptions. Both Astropy classes with the scope and
  both local classes are tested with ties, unique indices, shuffled
  input, failed insertions, assignment, row removal, frozen edits and
  index removal. A direct byte assignment can raise a ValueError when
  Astropy compares bytes with decoded text. Compare both the exception
  and state after the attempt. [Buffer tests](../../../tests/test_native_buffers.py)
  check aliases, alignment, shape, strides, write protection and dtype.
* The installed [upstream index suite](upstream.py) passed 565 tests
  in each mode locally, with identical setup, call and teardown outcomes.
  No Rust sort was observed there. These are fallback checks.
* The catalog driver checks all retained observations against the
  unmodified Astropy visit for that case. The report also compares
  previous catalog observations and independent FITS digests. In the
  redshift case, the packed input has the prior output's column values
  and index permutation. Its column-state digest is pinned separately
  because reopening changes strides and flags. RSS covers the process.
  Dispatch is audited in warm-up only.

The tests do not exhaust all layouts, sizes, byte patterns, metadata
states or downstream edits. Binding restoration and selection state are
empirical. There is no proof of Python object equivalence, performance
on another CPU, uncached storage speed or frequency in astronomy.

## Replay the local checks

From a checkout with the locked release extension built, run

```sh
export PYTHONPATH="$PWD/src:$PWD"
cargo test --locked --lib index_order
uv run --locked --no-sync python -m pytest -q tests/test_column_sort.py tests/test_native_buffers.py
d=$(mktemp -d)
for mode in stock rust; do
  uv run --locked --no-sync python docs/benchmarks/development350/upstream.py "$mode" "$d/$mode.json"
done
cmp "$d/stock.json" "$d/rust.json"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python docs/benchmarks/development350/prove.py
```
