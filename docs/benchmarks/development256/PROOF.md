# Parity argument and test boundary

## Contract

The reference is the unchanged Astropy 7.2.4 distribution on CPython
3.12.16 with NumPy 2.5.5 and the [recorded host](raw/environment.log).
The objects under test are the three biweight estimators over axes and
default callbacks on table groups, single grouped columns or packed light
curves. For a qualified reduction require the same numerical bits,
shape, dtype and public output behavior. Check input immutability, selected
metadata and caches, output storage, scope lifetime, warning category and
message, and exception type and arguments where exercised. Input layouts,
settings and numerical limits are listed in the [API guide](../../robust-statistics.md#batches).
Existing whole-array scalar routines have a separate contract.

The [scope](../../../src/rastropy/stats/_biweight.py) wraps only recognized
top-level identities on the main thread. Photutils needs to have imported
its background functions first. Calls through an old alias can keep the
original implementation. The wrapper checks an active owner and thread,
binds the reference signature, and delegates binding errors to the original.
Exit deactivates the owner and restores saved identities in reverse order
when the wrapper still owns them. A foreign replacement survives exit.
These are synchronous scopes. Module attributes are temporarily visible
to other code even when its calls delegate. Assume no concurrent reloading,
input mutation or changes of the numeric environment.

## Why the algorithm matches, subject to the assumptions below

1. For a complete partition, boundaries start at zero, increase strictly
   and end at the number of values. Adjacent half-open segments are
   nonempty and disjoint. Induction on the boundary index gives coverage
   of each position exactly once. Every segment computes one result.
   Identity and partition checks occur before acceleration. Aligned
   snapshots of both input arrays are owned before the GIL is released.
   Unaccepted values cause the native call to return no result. A late
   rejection discards the provisional vector. The array or column is then
   recomputed through the reference. Other columns are independent.
2. For a C-order array, moving a single axis last and copying in C order
   enumerates remaining indices in their original lexicographic order.
   Flattening ordered trailing axes yields consecutive equal-width blocks.
   Reshaping the output restores the shape with exactly those axes removed.
   A grouped table provides group boundaries directly. The packed
   optimization needs distinct IDs. Reducing one record per ID and
   permuting those results by ascending ID then agrees with stable expansion
   and grouping because the per-ID visit order is identical. Repeated IDs
   require expansion.
3. Conversion from the admitted integers and float32 to float64 is exact.
   With NaN omission, only the order-statistic scratch space is compacted.
   Select the central value or mean of the two central values. Selection
   returns the same order statistics as sorting. Permuting scratch storage
   preserves the deviation multiset. A second median of absolute deviations
   yields the same MAD. The summation identity normalizes signed zero.
   A zero MAD gives the center for location and positive zero for dispersion.
   An all-NaN segment defers to reproduce warnings.
4. Set `d = x − median`, `u = d / (c × MAD)`, `w = 1 − u²`. Accept
   exactly `|u| < 1`. With `c = 6` add `sum(d × w²) / sum(w²)` to the
   center. For `c = 9` compute `n × sum(d² × w⁴) / |sum(w × (1 − 5u²))|²`.
   The default count includes finite outliers. The modified count uses
   accepted points. NumPy supplies the square root for scale. Excluded
   observations and ignored NaNs leave zero lanes in their original slots.
   Omitting those slots could change the addition tree.
5. Bounds matter because the reference evaluates powers before masking.
   For nonzero MAD, admitted `|d| ≤ 2 × 10³⁰` and `|u| ≤ 10²⁰` bound the
   largest pre-mask variance term by about `4 × 10²²⁰`, far below the
   float64 overflow threshold. Zero MAD uses the explicit reference result.
   Positive MAD below `10⁻⁴⁰`, nonzero input magnitudes outside
   `[10⁻³⁰, 10³⁰]`, larger normalized values, a denominator sum with
   magnitude below `10⁻¹⁰` or nonfinite results trigger fallback.
6. Given the same rounded elementary operations and summation order, each
   leaf of each partial sum agrees. Induction over the pairwise tree
   (or the ordered accumulator for a slow axis) gives equal totals.
   For contiguous sums the common implementation uses eight lanes through
   width 128, recursively splitting longer runs on multiples of eight.
   Under eight values it adds sequentially. The reference scalar
   denominator uses a scalar power. The array denominator uses a multiply.
   Rust requests a real power for exponent four. The [power probe](raw/stress.json)
   found 99,200 differences from repeated squaring among 200,000 fourth
   powers and 152 differences between scalar squaring and multiplication.
   Substituting algebraically equivalent expressions would violate the
   bit-level contract here.

These establish partition, order, algebraic and conditional rounding
arguments. They do not verify the compiler, NumPy internals or system math
library. The implementation checks the versions, default error settings,
buffer size, floating-point controls and relevant reducer identities.
Variance and scale decline the AVX-512 NumPy path. NaN-aware dispatch also
requires NumPy's own reducers. Exact parity of the power, median, reduction
and square-root instructions on every allowed build remains an assumption.
The guards do not certify modified dependencies, altered internals present
before import, untrusted array memory or concurrent observers.

## What was checked

* [Finite enumeration](finite.py) exhausts the 137,256 ordered rows of
  lengths 1 through 6 over `{-9, -6, -1, 0, 1, 6, 9}`. For each length,
  int16 rows are batched along the final axis, repeating small grids only
  to exceed the dispatch minimum. Location and both sample-size options for
  variance and scale yield 686,280 comparisons. Assert exact agreement
  with Astropy for every returned bit, descriptor and covered warning.
  [Results](raw/finite.json) also compare to an independent polynomial
  using rational arithmetic on all 1,715 multisets. Dividing by `max(1, |reference|)`,
  the largest error was below `9.2 × 10⁻¹⁶`. Conversion to float64 and
  the final square root round the oracle. This is exhaustive only for
  the stated grid, packing, methods and environment.
* [Stress tests](stress.py) compare dense and grouped outputs at widths
  up to 4,096 including 7–9, 127–129 and 599–601. The 2,160 dense
  calls cover 9,224,160 inputs and 70,720 estimates. Grouped comparisons
  cover 2,421,342 inputs and 18,564 estimates. The stress results from the
  editable build and installed wheel were identical.
* [Public API tests](../../../tests/test_biweight_batch.py) cover ordinary
  and masked inputs, altered reducers, changed defaults, units, packed
  records, late refusal, exact cutoffs, nonfinite values, byte order,
  layout, bad axes, argument errors, context nesting, thread escape,
  replacement and restoration. [Native tests](../../../tests/test_native_buffers.py)
  include misalignment. Data and offset length limits are code guards.
  This is not an enumeration of all lengths, partitions or bit patterns.
* [Upstream tests](raw/upstream) check stock and scoped Astropy and Photutils
  against identical source files and test identities. The Astropy examples
  delegated. Photutils exercised 72 native location and 81 scale calls.
  The two common Photutils skips cover an optional plotting dependency
  and installed Astropy clipping behavior.
* For the observations, [admission](raw/gates) and every timing worker
  compare SHA-256 digests of every output element plus descriptors and
  selected state. This assumes digest collision resistance and honest
  measurement. Validation of 257 independently indexed sources per
  catalog gate supplements the complete stock result. Outputs omitted
  by a changed interface, such as expanded intermediate tables, cannot be
  called equivalent intermediate states.

Unresolved observables include global floating-point status flags, warning
source locations, stack traces, allocation and memory exhaustion behavior,
identity while a scope is active, pickling temporary wrappers, arbitrary
private object state, and behavior under adversarial mutation. The local
Table subclass has a different type. The packed path is a separate API.
The tests provide no universal drop-in or speed guarantee.
