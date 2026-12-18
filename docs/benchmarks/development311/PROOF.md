# Reading a retained coordinate grid safely

This page separates claims about integer indexing from the numerical
behavior observed in the installed Astropy and Reproject versions.

## Admission and effects

The existing [mapping contract](../../wcs-reuse.md) and [interpolation restrictions](../development291/PROOF.md)
still apply. Request `accelerate_pixel_mappings(reproject=True, max_bytes=...)`
with positive capacity and interpolation enabled. Only an active owner
on the main thread can take the new route. The retained storage policy,
eviction order and byte charges are the same as before. No detector or
resampled pixel values are cached.

Reproject's public dispatcher allocates or validates the destination.
The [adapter](../../../src/rastropy/wcs/_sample.py) checks the installed
Reproject 0.21.0 implementation, the live bindings and code, the call
signature, the floating-point environment and an ordinary two-dimensional
array with a compatible image dtype. Accept a nearest or bilinear
round-trip call on two celestial WCS objects, no caller-supplied footprint,
a native writable contiguous binary64 output and an input disjoint from
that output. Both output dimensions must be at least two. There must be
8,192 to 16,777,216 output pixels. The ordinary WCS validator runs.
Unknown layouts, cache misses, unrecognized lists and unsupported image
values return to the original implementation. That implementation can
still accelerate an individual operation within the scope.

The input key includes both current WCS models, coordinate rank, length
and the round-trip flag. The [existing checks](../../../src/rastropy/wcs/_mapping.py)
cover in-place changes through live WCS arrays and the frame caches.
The cache holds an independent copy of each original input column and
the interleaved output. The [new path](../../../rust/src/wcs_cache.rs)
marks an entry as a grid only after checking every input bit. It samples
the live image using that entry and promotes it on success. As with an
ordinary hit, fresh models get a short reference call when lazy state
requires initialization. A decline discards private scratch space.
After validation, the wrapper writes the caller's output in place.
If requested, a new binary64 footprint contains one for each non-NaN
value and zero elsewhere. Exit clears the cache, restores owned bindings
and preserves replacements installed by other code.

## Conditional equivalence

1. For height `h` and width `w`, Reproject constructs zero-origin axes,
   meshes them with `indexing="ij"` and flattens in C order. For row `j`
   and column `i`, element `k = j*w + i` is the pair `(i, j)` passed
   to Astropy. These integers up to 2²⁴ are representable in binary64.
   The first nonzero y is at `w`. Widths of one and single rows are
   excluded. A different factorization of the length has a different
   width and cannot select this entry.
2. Start the difference accumulator at zero. For each pair, bitwise OR
   the XORs of both actual and expected component encodings into it.
   A set bit can never be cleared. By induction, zero at the end implies
   equality for every pair, including both zero signs. The source model
   and full shape must also match. This argument assumes the Rust slice
   contains the checked values throughout insertion.
3. A finite retained point occupies slots `2*k` and `2*k+1` for x and y.
   The earlier implementation reversed the column views and stacked y
   at `k` and x at `n+k`. Both layouts feed the same ordered y and x
   values to the [shared sampling loop](../../../rust/src/wcs_sample.rs).
   The half-pixel edges, last-pixel reflection, NaN handling and
   intermediate float32 rounding use the same arithmetic. No coordinate
   transform, weight or pixel value is approximated by the new route.

[Five Z3 checks](prove.py) establish the bitwise induction step,
row bounds, first-row condition, pair bounds and axis indexing in
an integer and bit-vector model. The model assumes valid dimensions,
integer axes and correct slice construction. It does not prove compiled
machine code, floating-point calculations or the behavior of WCSLIB.

## Independent check of the timing intervals

The [verifier](verify.py) recomputes the exact bootstrap distribution for
each comparison from rational ratios of nanosecond readings. It accounts
for all 8⁸ ordered samples of eight rounds. For distinct central ranks
`i < j`, choose the four positions occupied by the lower half. Count
four draws with maximum `i` and independently four with minimum `j`.
For equal central ranks at most three draws can lie strictly on each
side. Ranks remain distinct even when their observed times tie. These
disjoint cases sum to 16,777,216 draws per comparison.

For all 18 comparisons, the median and the two percentile endpoints
from the planned 10,000 draws agree with this enumeration to three
decimal places. This checks the arithmetic on these records. It does
not establish how well eight rounds capture future performance.

## Empirical checks and unresolved gaps

* [Differential tests](../../../tests/test_pixel_mappings.py) compare
  output and footprint bytes, layout, object identity, fresh model
  state, warnings and exceptions. They change pixels and orders in
  place, corrupt earlier outputs, construct near-miss coordinate lists
  and exercise eviction, binding changes and other threads. After rejection
  of an invalid shape, dtype or return type, the next valid call must
  return the supplied output view, write only inside it and use the
  retained mapping. These tests compare the exception class and arguments,
  backing storage and WCS state with the unscoped sequence. Rust tests
  corrupt each entry of several grids in turn.
* [The upper boundary](boundary.py) uses the first original FITS exposure
  projected onto a denser grid. A nearest-neighbor run fills the mapping
  cache. Its arrays are overwritten, then a bilinear hit is compared to
  stock round-trip coordinates and interpolation over 64-row strips
  using global indices. At 4,096² positions the [local record](boundary.json)
  has 16,450,268 finite results. Each strip matched in all image and
  footprint bytes. Denser sampling adds no observational resolution.
* [The guide](METHOD.md) checks every monitored scientific product against
  a frozen reference in each process. Digest comparisons assume collision
  resistance and cannot recover unobserved state.
* A local run of the installed test modules was interrupted before it
  produced a report. In a [fresh hosted comparison](https://github.com/BowangLan/rastropy/actions/runs/50200072030/job/154818917011)
  each interpreter reported 532 passed, 141 skipped and 138 deselected.
  The [record](upstream.json) matched the [earlier reference](../development285/tests-stock.json)
  on file hashes, versions, outcomes and 25 warnings. The scope counted
  3,514 mapping fallbacks, 408 Rust image samples and **zero direct grid
  samples**. These six installed modules exercise delegation and sampling.
  The guide, boundary run and integration tests exercise the new grid path.

Assume sufficient memory, valid NumPy buffer lifetimes, no concurrent
mutation of arrays, WCS objects, process settings or installed code,
ordinary IEEE rounding with gradual underflow, and the pinned dependency
versions. The earlier 17-point projection guard is a diagnostic, not an
all-pixel proof of Astropy transforms. Exception locations, C status flags,
allocation failures, profiler events, arbitrary monkeypatches, private
cache identity, inputs outside the guards and other hardware remain
unproved. The selected observed sky field and finite test cases do not
establish equivalence over every legal coordinate or image.
