# Stable grouping and selection

**What is proven.** The arithmetic statements below are checked in a
mathematical model. There is also a conditional argument for sorting
runs instead of rows. All claims about complete Python and compiled
behavior are empirical. This study does not certify an entire Python
program, compiler or third-party dependency.

## Reference and admission

The reference is Astropy 7.2.4 using NumPy 2.5.5 on 64-bit Linux.
See the [grouping source](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/groups.py),
[unique source](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/operations.py)
and the [public API](https://docs.astropy.org/en/stable/api/astropy.table.unique.html).
The newest public documentation can describe later versions. The
[reference process](raw/reference.jsonl) records digests for the
installed implementation.

* The [grouping guards](../../../src/rastropy/table/__init__.py)
  require exact supported Table or QTable classes, no indices, and
  one through eight different named one-dimensional integer or boolean
  columns. The new copy path further requires 4,096–32,000,000 rows,
  unmasked contiguous ordinary numeric Columns, simple metadata and
  string or absent formats and descriptions. Dtypes must be plain
  integer, floating or complex with widths at most 8 bytes (16 for
  complex), with 1–4,096 bytes per column per row. Payloads can have
  more dimensions. This excludes boolean columns from this new path.
* Only a single integer key can use compact runs. The private Rust
  planner needs at least 256 rows. It screens 32 leading comparisons
  and four 16-comparison windows. A full scan must establish at most
  floor(n/8) runs. A sampling miss or an excess of runs switches to
  stable row indices. Irregular and multi-key inputs can still save an
  intermediate table copy. Other layouts keep the previous guarded
  implementation or Astropy. Astropy's existing unique aliases use
  scoped grouping. Only the local unique function selects rows directly.
* Require valid NumPy buffers, sufficient memory, unchanged ordinary
  library implementations, no concurrent mutation and standard
  metadata behavior. A raw private buffer call has a narrower contract
  than the public API. The [clipped-statistics assumptions](../development246/PROOF.md)
  apply separately to reduction. Selection by last position depends
  only on order, never on a time column.

## Ordering argument

Partition the input into consecutive maximal intervals of equal keys.
The partition covers each position exactly once because each transition
ends one interval where the next begins. A full scan creates a boundary
at every adjacent key change. In a fixed-width integer type each value
has a unique byte encoding. Flipping its sign bit for a signed type
converts the order to unsigned rank. Extending that rank to 64 bits
and toggling bit 63 converts it to the signed radix sort domain.

Assume the existing radix routine gives a stable permutation of interval
representatives. Concatenation of intervals in that order is a permutation
of all rows. Different keys are in increasing order. Equal keys in
different intervals retain their relative order by stability of the
representatives. Inside one interval, copying from low to high source
positions preserves row order. These properties determine the same
permutation as a stable ascending sort of individual rows. Offsets are
prefix sums of interval lengths. A new group begins precisely where
adjacent sorted representatives differ, including when separated runs
of an equal key become neighbors.

For a group of intervals [a, b), the first source row is start[a].
The last is start[b−1] + offset[b] − offset[b−1] − 1. The group has
only one row exactly when offset[b] − offset[a] equals one. The dense
case has interval length one and identity offsets. This yields the
same row choices as grouping and slicing by first, last or singleton.
It does not by itself establish column, table or warning semantics.

## Checked parts

[Z3](proof.py) checked [25 satisfiable sets of assumptions and unsatisfiable
counterexamples](raw/proof.json). Sixteen statements cover endian decoding
and order with equality for arbitrary 8-, 16-, 32- and 64-bit words. Nine
cover the window indices, valid source addresses, within-run order,
conditional cross-run order, last and singleton cases, positive lengths,
total byte bound and individual byte addresses. These are hand-written
formulas. They assume the input partition and stable ordering where
specified. No translation of Rust, PyO3, Astropy or NumPy into Z3 was
performed.

[Native tests](../../../rust/src/table_runs.rs) enumerate all 65,536
16-bit patterns for both byte orders and signedness choices, plus all
2,187 length-seven words over three symbols, expanding each symbol to
40 rows. That finite family is compared with a stable reference sort
and boundary computation. The gather validates every span before writing
and checks byte address overlap against both index arrays and the
source. The private routine permits repeated in-range source spans.
The planner is responsible for producing a permutation.

## Empirical comparisons and unresolved cases

* [Public differentials](../../../tests/test_table_run_gather.py)
  compare first, last and singleton selection, separated equal runs,
  dense permutations and multiple keys. The tests include big-endian
  values, uint64 extremes, NaN payloads, signed zero, infinities,
  read-only input, tensor columns and randomly generated catalogs.
  They inspect lazy caches before observation, parent links, group
  indices and their bases, dtype and flags, protocol-5 pickle bytes,
  units and metadata, then edit the results and recheck the inputs.
* [Error tests](../../../tests/test_table_multikey.py) exercise invalid
  keep values and argument precedence, masks and silent handling.
  [Buffer checks](../../../tests/test_native_buffers.py) and targeted
  malformed plans cover underflow, oversized positions, aliasing,
  alignment, contiguity and read-only destinations. Exceptions from
  a changed native binding must leave scoped methods restored.
* The [stress run](raw/stress.json) verified the gathered keys for
  18,700,759 survey rows, including 899,259 distinct light curves.
  No nonfinite times, ties or decreasing times occurred within any
  curve. A separate search over good row positions recovered the exact
  47,319 final magnitudes. The synthetic limit case checked 32 million
  rows in four million runs, separated keys and three-byte payloads.
  One excess run and one excess row each made the planner decline.
* [Every timed output](raw/measure.jsonl) is checked against the
  independent Astropy run, including input and output bytes, keys,
  statistics, candidate selection and recorded table state. The
  [admission trace](raw/gate.jsonl) also checks compiled call counts.
  No performance result is evidence of equality.
* Arbitrary subclass hooks, fabricated array layouts, concurrent
  mutation, allocator failure and altered implementations are outside
  the argument. The complete space of admissible inputs, metadata
  alias graphs, lazy-cache histories and floating-point cases has
  not been exhaustively compared. Different dependencies or platforms
  require revalidation. Survey checks use hashes and inspect a selected
  set of observables. They assume collision resistance and cannot rule
  out differences in unrecorded observations.
