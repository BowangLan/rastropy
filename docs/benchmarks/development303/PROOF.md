# Two-part time indices and limits of equivalence

The accelerated domain is a subset of Astropy 7.2.4 on the main thread,
Linux x86-64, native binary64, nearest rounding, gradual underflow and
masked hardware exceptions. Use the locked dependencies. The opt-in
scopes temporarily own a method on a shared class. A context check
restricts native calls. Other threads can observe a changed method object.
Neither scope offers transparent method identity during execution.

## Input contract

* Use an ordinary Astropy Time or the exact Rastropy Time subclass for
  both keys and column. Use one of TAI, TCB, TCG, TDB, TT, UT1 or UTC
  throughout a search. The numeric Julian date parts must be unmasked,
  aligned, C-contiguous, native float64 arrays, one-dimensional in the
  index and scalar for queries. Read-only data is allowed.
* The [format allowlist](../../../src/rastropy/table/_time_lookup.py)
  includes JD, MJD, ISO, ISOT, Unix, GPS and CXC seconds. The constructor
  study revision also admits standard Unix TAI, numeric and string Julian
  and Besselian epochs, datetime, datetime64 and FITS formats. Custom
  format state, local format overrides and attached locations may
  trigger delegation. The guards check internal array and cache types.
* Point access accepts a scalar or a Python list of up to two million
  scalar values. Native matches are limited to four million returned rows.
  A list preserves input order, duplicates and NumPy integer scalar types.
  Time arrays retain upstream behavior. Inclusive slices can have a missing
  endpoint. The reference interprets the slice before row materialization.
* The index must be an original, unfrozen, single-time-column SortedArray
  with ordinary contiguous signed 64-bit row labels. Ranges on unique
  indices delegate. The current revision allows a second ordinary Column
  index when looking up times. TableLoc retains index selection, empty
  sequences, deprecated syntax, row/scalar conversion and table creation.
  A miss or rejected batch delegates in full before changing caches.
* The separate order check accepts ordinary vectors of at least 4,096
  dates and axis `None`, `0` or `-1` with a Python int for numbered axes.
  Astropy ignores the requested kind. Only already ordered, finite inputs
  take the fast path. TimeDelta, other axes, subclasses, masks and disorder
  use the original sort.

## Checked implications

[prove.py](prove.py) uses Z3 to reject a counterexample to each of six
integer or real-arithmetic claims. The assumptions include identical
finite comparison signs and valid Python-sized arrays. The solver checks
satisfiability of each domain before checking the negated claim.

1. With `0 <= lo < hi <= n < 2**63`, both midpoint formulas agree, the
   probe is in bounds and advancing one position is safe.
2. For either side and each sign, the two branch structures give the same
   next interval and strictly reduce its length. Starting at `[0, n)`,
   induction gives identical endpoints for identical probe outcomes.
3. If comparisons partition the vector, both branches retain the partition
   point. At length zero this identifies the returned bound.
4. Offsets within a duplicate run stay within its half-open bounds.
   Valid original row numbers compare at or above zero and below `n`.
   Python still performs the secondary row-label search for windows.
5. Lexicographic order of finite, already rounded high and residual
   pairs is transitive. The adjacent-pair scan therefore establishes
   order throughout the vector.
6. Original row numbers break ties in ascending order. A stable sort of
   that sequence returns the identity permutation, including duplicates.

These are proofs about a model. They do not verify the compiled extension,
NumPy, PyO3 borrowing, cache transitions or the entire Python implementation.

## Empirical obligations

The [kernel](../../../rust/src/index_lookup.rs) evaluates
`(q1 - day) + (q2 - fraction)`, in that order, for both bounds.
It never uses a single rounded JD for equality. The order check instead
uses the exact Astropy sort keys `high = day + fraction` and
`low = (day - high) + fraction`. The argument assumes ordinary finite
IEEE arithmetic with no reassociation. It also assumes equality under
reversal of the subtraction operands, including signed zero.
[numerics.py](numerics.py) exercised 24,016 endpoint queries on all
nonempty multisets of length at most six from eight fractions, including
subnormals and both zeros. Another 216 order checks and 1,692,558 query
and row pairs compared the native result to Astropy sorting and independent
full-vector comparisons. This samples floating-point behavior.

[Lookup tests](../../../tests/test_time_index_lookup.py) compare repeated
calls, lazy scale and weak reference caches, failed searches, warning
and exception details, flux bytes and units, leap seconds, aliases, index
rebuilding and changes to query values. [Order tests](../../../tests/test_time_index_order.py)
check threshold boundaries, residual inversions, ordering buffers, owning
permutations, disabled execution, copied contexts and scope restoration.
The installed table index and time-series tests ran unchanged in separate
processes. Locally 664 passed in each arm, with four native point calls and
one native interval in the scoped run. Only the status of each test stage
was compared across those processes. Three warnings were reported in
each arm. The dedicated differential tests check warning payloads.

Unresolved areas include foreign patches installed before import, registry
and private-state mutation, concurrent writers, weak reference lifetimes,
allocation failures, tracebacks, CPU flags beyond the checked controls,
other architectures and dependency versions. Time comparison and sorting
are distinct upstream operations. No general equivalence between those
two definitions is assumed. The study verifies selected observations
and ECSV bytes for these inputs. It leaves population speed and complete
scientific equivalence open.
