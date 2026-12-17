# Nearest-neighbor correctness and open obligations

The [Python path](../../../src/rastropy/coordinates/matching.py) preserves
Astropy's construction of the actual SciPy tree and both frame transforms.
The [Rust routine](../../../rust/src/nearest.rs) is a substitute for the
first Euclidean query on that tree's unit-sphere positions. An index is a
row number in the input catalogue. Query order, duplicate positions,
tie selection and the returned angle and distance are observable.

## Contract

Use standard Astropy 7.2.4, NumPy 2.5.5, PyERFA 2.0.1.5 and SciPy 1.18.1
with the supported floating-point profile, 64-bit indices, default error
settings, the SciPy Cython buffer helper and unchanged built-in bindings.
Testing uses Linux x86-64. Assume ordinary valid array storage, stable
frame and cache state, sufficient memory and no concurrent mutation.
The geometry scope routes the owning main-thread context. Other threads,
saved aliases and later calls outside that scope use the original method.
Rastropy's own public imports can also use this path directly.

Select exact Astropy or Rastropy SkyCoords with 1D direction-only ICRS
or Galactic data, the same frame, no additional frame attributes or
differentials and no extra instance fields beyond coordinate metadata.
Use aligned contiguous finite float32 or float64 longitude and latitude
with standard degree, radian, arcminute, arcsecond, milliarcsecond or
hour-angle units. Require integer rank one, both lengths from 8,192
through 5,000,000, and at most four catalogue entries per query on
average. The cache argument is a nonempty string with no existing
entry or `False`. Existing trees take the established repeated-call path.

Astropy still computes directional conversions and angular separations.
The Rust search operates on the resulting Cartesian doubles, also when the
input angles are float32. Private inputs must be C contiguous, native,
aligned triples with components in [−2, 2] and a complete permutation
of catalogue row IDs. Bad layouts and invalid worker limits raise
`ValueError`. Invalid values, invalid permutations and exceeded traversal
budgets decline the private call. A decline hands the full query to
SciPy. The real tree is installed only after separation and construction
of the results succeed. The temporary Rust index ends within this call.

## What is proved

[prove.py](prove.py) checks 21 lemmas, including six [shared worker
lemmas](../development279/prove.py). Each solver query checks that the
premises have a witness and that a counterexample is unsatisfiable.
The models use integers and reals.

* Every accepted row ID is in range and has a unique slot, checked by a
  seen bitmap. With n distinct IDs in n slots this exhausts the catalogue.
  Each split yields two disjoint nonempty ranges covering its parent,
  even for a poor guess about spatial order. The row and child offsets
  fit the declared bounds. The depth-first traversal pushes at most one
  deferred sibling per level. It pops only nonempty stacks.
* The actual leaf extrema enclose the leaf. Coordinatewise union
  encloses both children. Each coordinate gap is a lower bound on
  absolute displacement to every contained point. Squaring and summing
  gives the distance bound. SciPy's [sliding midpoint partition](https://github.com/scipy/scipy/blob/v1.18.1/scipy/spatial/ckdtree/src/build.cxx)
  motivates the split guesses. No assumption about sorted order or a private
  C node layout enters this pruning argument.
* Between nearby queries a worker may reuse a subtree. Let E be the
  smallest squared box distance to any sibling along the first descent
  from an earlier query. Every point outside the retained subtree was
  at squared distance at least E. Require both the squared displacement
  of the next query and a padded squared distance to a real seed point
  to be below 0.24 E. A competing outside point would have old squared
  distance at most twice the sum of those two bounds, less than 0.96 E.
  This contradicts its exclusion. One solver inequality also checks
  slack under an assumed relative error of at most 0.001 in complete
  squared distances. Establishing such an error bound in machine
  arithmetic is a separate obligation.
* The real-arithmetic tie threshold is monotone in the current best
  squared distance. The scan keeps the best ID and a bit indicating
  whether the runner-up exceeds the padded limit. An improved best uses
  the previous best as runner-up. Later near ties clear the bit.
  Pruned subtrees beyond an earlier limit cannot contain a later
  winner or near tie. Every ambiguous result is retried in a single
  SciPy batch in the original query order.

These are conditional results about the model. The correspondence
between Rust and the model is reviewed and tested. The code itself
has no end-to-end formal verification.

## Numerical assumptions and evidence

The kernel accumulates the three squared differences in coordinate
order then takes one square root. This follows SciPy's [distance
implementation](https://github.com/scipy/scipy/blob/v1.18.1/scipy/spatial/ckdtree/src/distance.h)
and [rank-one query](https://github.com/scipy/scipy/blob/v1.18.1/scipy/spatial/ckdtree/src/query.cxx).
For each squared distance d the comparison margin is
`d * (1 + 1e-8) + 1e-290`. This conservatism is a dispatch choice.
No numerical tolerance is accepted in the differential output checks.

The index result preserves the SciPy [Cython array construction](https://github.com/scipy/scipy/blob/v1.18.1/scipy/spatial/_ckdtree.pyx)
with a writable memoryview above a private owning array. Tests check
the view hierarchy down to the underlying storage. The implementation
depends on the pinned Cython utility bundled with SciPy. A changed build
of the same version may still behave differently.

[Public differential tests](../../../tests/test_nearest.py) check both
frames, mixed widths and angular units, rank errors, NaNs, poles,
antipodes, wrap, coincident points, corrupted caches, failures during
separation, user hooks and method restoration. They compare warnings,
exception classes and arguments, returned values, dtypes, strides,
ownership, unchanged input columns and the stored tree and representation
caches through first call, reuse and eviction. [Native buffer tests](../../../tests/test_native_buffers.py)
include unaligned storage. Rust tests check recomputed bounds under a
permuted order and the all-duplicate work limit.

[qualify.py](qualify.py) enumerates every unordered triple from the 27
points in {−1, 0, 1}³, all six permutations and every query in
{−1, −½, 0, ½, 1}³. The [record](qualification.json) reports
2,193,750 exact comparisons to brute force, including 458,028 tied
cases marked for SciPy. This is exhaustive only on that finite lattice.
It exercises single leaves. The larger tree tests and actual catalogues
provide independent evidence about branch pruning. In fresh processes,
self-matching an equatorial ring at 8,191, 8,192, 8,193, 5,000,000 and
5,000,001 entries returned every own index and zero distances. Cache
and result fingerprints matched stock on the same host. Only the three
in-range sizes took the Rust query.

Remaining gaps include a floating-point proof covering subnormals and
every compiler or CPU, conformance of the private Cython interface on
alternative wheels, exhaustive state and exception equivalence, and
unobserved cases of SciPy pruning. Deliberate changes to private internals
or mutating objects during a call can evade the guards. The earlier
[stock controls](../development307/PROOF.md) isolated cross-host
differences in Astropy's separation array. The verifier accepts only
previously recorded stock profiles and always requires exact equality
between builds within the same run.
