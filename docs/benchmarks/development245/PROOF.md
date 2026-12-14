# Sorting semantics, proof obligations and evidence

This is a conditional argument about the ordering algorithm plus executable
checks on a single release build. **Full observational equivalence across all
Astropy inputs remains unproved.** See the [measured application](REPORT.md),
[Python admission](../../../src/rastropy/table/_sort.py),
[Rust ordering](../../../rust/src/table_sort.rs),
[radix pass](../../../rust/src/table.rs) and
[generic comparator implementation](../../../rust/src/table_duplicates.rs).

## Reference and admitted calls

The reference is [Table.argsort and Table.sort in Astropy 7.2.4](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/table.py#L3573-L3702)
with NumPy 2.5.5 on x86-64 Linux, native 64-bit indices and default NumPy
error handling. The online [table guide](https://docs.astropy.org/en/stable/table/modify_table.html)
and [NumPy argsort guide](https://numpy.org/doc/stable/reference/generated/numpy.argsort.html)
describe the APIs. These guides can move ahead of the measured releases.

* Local Table and QTable, or original classes inside the explicit scope.
  Exact ordinary table and column types only. No indices, masked tables,
  MaskedColumn, custom mixins, subclasses or selected array-valued rows.
  Unselected ordinary payloads may contain vectors. Flat Column and plain
  Quantity keys use the stored values without unit conversion.
* 4,096 through 32,000,000 rows inclusive. Use two through eight distinct,
  nonempty field names in a plain list or tuple. For `argsort`, omitted or
  empty keys can select all one through eight columns. Explicit single keys
  stay with Astropy, whose single-column path can return a Column with a
  different numerical tie order. `sort()` still requires keys or an index.
* Canonical Boolean values, integer widths 1, 2, 4 or 8 bytes and IEEE binary32
  or binary64. Both byte orders, finite values, infinities, signed zeros and
  quiet NaNs. Metadata-bearing dtypes, signaling NaNs and noncanonical Boolean
  bytes decline. Strided arrays are made contiguous and raw bytes are read
  without typed alignment assumptions. Keys are read without modification.
* Exact Boolean reverse and standard kind spellings. Stable and mergesort
  require stable ascending order. Default, quicksort and heapsort require
  the observed generic permutation, including duplicates. In this specific
  NumPy source [PyArray_ArgSort clears the heapsort flag](https://github.com/numpy/numpy/blob/afcbc6d21a88a7b59c5bfe115198e24ed51b3dae/numpy/_core/src/multiarray/item_selection.c#L3341-L3430).
  The first implementation used a separate heap sort and failed duplicate
  tests. A later change removed that branch. Heap fallback inside generic
  introsort still matters.
* The public path declines to Astropy on unsupported inputs or disabled
  acceleration. The private Rust primitive also validates key counts,
  descriptor syntax, lengths, contiguity and method. It can return None
  on a valid but unsupported layout. Errors for malformed private buffers
  are an internal contract separate from the public API.

## Conditional equivalence argument

1. **Order embedding.** Decode each scalar in its declared byte order.
   Bias a two's-complement integer by toggling its sign bit. This rotates the
   two unsigned half ranges into signed order and is injective. For a float,
   place all NaNs above positive infinity, both zeros at the sign-bit value,
   positive values above that, and reverse the magnitude order below zero.
   Ordered comparisons and equality of these codes therefore equal the
   reference real order, including ties. The common chronological path
   admits only nonnegative, finite binary64 bit patterns with a clear sign
   bit. Raw unsigned comparison is valid throughout this subset. A negative
   zero, infinity, NaN, or incompatible pattern goes through the general
   checks before returning a permutation.
2. **Stable radix induction.** In a byte pass, bucket starts are exclusive
   prefix sums of exact counts. Thus bucket intervals partition the output.
   Scanning the previous index list forward writes each row once and keeps
   equal-byte rows in input order. Starting from identity, induction over
   least to most significant bytes produces a stable scalar sort. Constant
   bytes can be skipped. Induction over fields in reverse priority yields
   the lexicographic order. Encoded-NaN and signed-zero ties remain tied.
3. **Contiguous runs.** Split at each change of primary code. The starts
   partition the original rows. Check every adjacent pair within each run,
   allowing equality only in stable mode. A monotonically increasing run
   sequence already has the required order. Otherwise stably order run
   representatives and check every new junction whose first keys coincide.
   For equal first keys, run order is original order. The junction and
   within-run checks imply global order by transitivity. Expanding every
   disjoint interval exactly once preserves equal-row order, or proves
   strict uniqueness in unstable mode. Declining this strategy discards its
   intermediate state and uses the general path.
4. **Unstable ties.** Without duplicates any sorted permutation is unique.
   Otherwise assign each distinct lexicographic tuple an increasing rank in
   the stable order. Place each rank at its original position. Comparing
   ranks yields exactly the same less, equal and greater decisions as
   comparing records. Starting from identity, if the comparison-dependent
   primitive follows the same steps as [NumPy's generic quicksort](https://github.com/numpy/numpy/blob/afcbc6d21a88a7b59c5bfe115198e24ed51b3dae/numpy/_core/src/npysort/quicksort_generic.cpp),
   induction over those decisions yields the same swaps, partitions and
   final indices. Exact implementation correspondence, including depth
   exhaustion and heap fallback, is a remaining proof obligation. A stable
   sort alone would be insufficient.
5. **Array and state.** Return an owning, writable NumPy intp array for the
   forward order. Reversal uses the same negative-stride view operation as
   the reference. That reverses ties too. Materialization calls Astropy's
   existing selection machinery. In-place sorting calls Astropy's own
   `index_mode`, take, assignment and column-replacement operations. Under
   the same pre-state and indices, those operations have identical inputs
   and execution order, including when two columns alias each other.
   The adapter calls `len(table)` to reproduce the lazy first-column cache.
   This argument assumes equality of all pre-state relevant to those methods.
   Private cache equality for all possible prior histories is unresolved.

[Z3 checks](proof.py) found [no counterexample](raw/proof.json) for 12
lemmas. Each premise was first checked for satisfiability. These cover
all finite-width signed order comparisons, both IEEE formats' less/equal
predicates including NaN, nonnegative chronological order, an interval
expansion bound, reversal and byte offsets. These are proofs of the stated
symbolic formulas using Z3 4.15.4. Binding the formulas to every compiled
instruction, allocator and Python observable is outside their scope.

## Empirical evidence

* [550 targeted tests](../../../tests/test_table_sort.py) compare full
  permutations, dtype, base storage, strides, flags, serialization,
  signed and unsigned extrema, endian swaps, NaNs, subnormals, reverse
  views, repeated keys across disjoint spans and source mutation. They
  also exercise read-only column replacement, shared storage, object
  contents, failures, warning category and text, restoration, backend
  disablement, conflicting bindings and saved aliases. Object arrays
  compare their values because their backing bytes contain addresses.
* The [finite checker](finite.py) exhausts all 29,524 sequences of lengths
  0–9 over three two-key tuples. Each is also tested with runs of length
  three. All 236,192 permutations across four explicit kinds matched the
  reference bytes. [Counts](raw/finite.json) include 118,062 ranked sorts.
  This exhausts the specified small language only.
* [Boundary tests](bounds.py) exercise one row below, at and above each
  public limit, with both reverse flags, stable ties and read-only
  storage. They compare every index with an independent analytic
  permutation and check the [actual route](raw/bounds.json).
* The [Butler integration](test_butler.py) calls the published downstream
  function, including a tied detector catalog with default sorting.
  Astropy's own [upstream tests](raw/upstream.log) all delegated in the
  sorting scope. They provide fallback evidence. There were 12 expected
  failures and one skipped test per upstream run.
* In a first table regression run, two old assertions treated any nested
  Rust call as evidence that group_by itself ran in Rust. The revised
  test disables nested optimization for the reference and checks both
  the delegated grouping operation and its numeric key sort separately.
  The same correction was needed for [two integration cases](../../../tests/test_integration_new.py).
  See [the earlier focused log](raw/nested-grouping.log) and
  [earlier full run](raw/before-errno-suite.log).

## Thread state and earlier failures

The first catalog adapter used `.view("u1")`. On this runtime, parsing
that dtype name reset the actual thread-local C `errno` from 33 to 0.
The [first controls](raw/before-errno.json) reproduced this in every one
of 1,536 local sorts. Stock Astropy preserved the value. The change to
`.view(np.uint8)` avoids string parsing. The [new controls](raw/ambient.json)
recorded **zero errno changes** in 1,536 local sorts and 1,535 valid
stock probes. One stock probe failed to prepare the desired nonzero
history and is recorded separately. The new regression tests check
initial values 0, 33 and 1,234 with the chronological, radix, ranked
and fallback paths through both local tables and the scope.

A separate issue remains open. The earlier full run and a [second
check](raw/ambient-failure.log) observed a change at byte 22 of the x87
instruction history in the time-series guard. That test exercises a
different subsystem. The [diagnostic](ambient.py) interleaves six
operations 512 times in each of three contexts. History bytes changed
in 269 local sorts, 1,259 stock sorts, 17 guard calls, 287 Python
loops and four empty controls. None of the explicit-restore controls
changed. Outside history, all valid before/after images in the final
probe agreed. The control counts cannot establish a cause, quantify
application failure rates or prove that both paths preserve identical
ambient state. The original guard assertions remain unchanged.

## Remaining limitations

Assume unmodified installed dependencies, ordinary descriptors, valid
NumPy buffers throughout the call, standard floating-point controls and
sufficient memory. The kernel retains the GIL. No concurrent input writers,
foreign descriptor changes or simultaneous scope owners are modeled.
The explicit scope temporarily changes a class method globally, and
already-bound methods can keep using the original. Main-thread and
context guards constrain dispatch. Subclass identity, traceback frames,
allocation failure timing, asynchronous interruption and every possible
cache history have no equivalence claim. The row limit controls individual
allocations. Total auxiliary memory is linear in rows plus copies of
noncontiguous keys, and callers can still exhaust available RAM.
Results do not extend automatically to another NumPy release, optional
third-party dtypes or forked builds.
