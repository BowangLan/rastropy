# When can a phase window be skipped?

The optimized scan in [bls.rs](../../../rust/src/bls.rs) uses an upper bound only
to reject windows. Every survivor goes through the original divisions, sign
check and objective formula, in original index order. This note proves a
conditional statement about the arithmetic predicate. It does not establish
unconditional equivalence of the extension, Python bindings or downstream code.

## Model and invariants

Assume binary64 round-to-nearest with gradual underflow, separate operations
in the indicated order, correctly rounded square root, no fused arithmetic or
exception traps, and the same input bytes and cumulative sums in both paths.
Use `u = 2⁻⁵³`, `a = 1 + u`, `b = 1 − u`, and `η = 2⁻¹⁰⁷⁴`. For any finite
result the absolute rounding error is bounded by `u |x| + η`. For a normal
exact result, the relative error alone suffices.

Let `w, r` be the already rounded inside and outside weights, and `y, z` the
corresponding already rounded weighted flux sums. Using those same rounded
differences avoids any assumption of relative accuracy under prefix
cancellation. Only lanes with both weights at least `2⁻⁵²` are eligible.
The [input bounds](../../transit-search.md) give `w,r < 10³⁷` and
`|y|,|z| < 10⁶⁹`. Up to two million products have magnitude at most about
10⁶⁰ each. Padding copies at most one additional pass over the contributing
bins and one overlap. Even a factor of ten on the absolute sums covers
prefix differences and the accumulated roundoff. The total weight limits
both valid weights. These loose bounds keep depths below 10⁸⁶, both scores
and the squared SNR below 10²¹², and the squared numerator below 10²¹⁴.
The right-hand threshold is capped before multiplication, leaving it below
10²⁶⁰. No overflow is needed for the argument.

## Exact inequality

For positive depth `D = z/r − y/w`, write

    U = w max(z, 0) + r max(−y, 0)
    D w r = w z − r y ≤ U
    likelihood = w D²/2 ≤ U²/(2 w r²)
    SNR² = D²/(1/w + 1/r) ≤ U²/(w r (w+r))

All quantities in these four lines are real expressions of the rounded
window inputs. In particular the two terms in U are nonnegative.

## Rounded comparison

Let `s` be the nonnegative incumbent at entry to the group, or zero before
the first valid window. Use exact `B = 2s`, `f = r` for likelihood or exact
`B = s²`, `f = w+r` for SNR. Put `R = B w r f`. Hats indicate the program's
rounded operations. It skips only if

    max(binary64(1e−170), fl(Û × Û)) < R̂
    Û = fl(fl(w max(z,0)) + fl(r max(−y,0)))
    T = fl(binary64(1 − 1e−10) × min(fl(B), binary64(1e148)))
    R̂ = fl(fl(w × T) × fl(r × fl(f)))

Suppose a skipped window would strictly improve the incumbent. These four
steps give a contradiction.

1. A rejection requires `B > 10⁻²⁸³`. For smaller B, even propagating an
   absolute error of η per operation and the maximum amplification
   `2 × 10¹¹¹` leaves the right side below the floor. Thus in a rejection
   the factors, T, both inner products and the final product are normal.
   Capping can only decrease the bound. With δ the stored discount,
   `R̂ ≤ δ a⁷ R`, so `R > 10⁻¹⁷¹`.
2. Let d be the computed depth and `V = d w r` exact. A final rounded score
   strictly above a representable s requires a pre-rounding score above s.
   In likelihood mode the first multiplication of `w/2` by d cannot be
   subnormal for such a winner. If it were, d would be below 10⁻²⁹⁰ and
   the final result would round to zero. Therefore `R < a V²`. For SNR all
   reciprocal and error operations are normal. The computed error is at
   least `b² sqrt((w+r)/(wr))`, so `R < V²/b⁴`. The latter inequality
   covers both modes and implies `V > 10⁻⁸⁶`.
3. Dropping negative contributions when bounding the rounded means and
   allowing for subnormal results gives `V ≤ a² U + 4η w r`. Therefore
   `U > 10⁻⁸⁷`, `V ≤ a⁴ U`, and `Û ≥ b² U − 4η ≥ b⁴ U`. Its square
   is normal in this case. The computed left side is at least `b⁹ U²`.
4. Now `R̂ < δ a¹⁵ U²/b⁴ < b⁹ U²`, which contradicts rejection.
   [bounds.py](bounds.py) checks the constant inequalities as rational
   numbers, including the actual stored floor and discount.

The incumbent never decreases. Rejection against an older incumbent remains
safe after another lane wins. A strict comparison preserves the first tie,
and a threshold of zero discards no eligible lane. All-zero weighted fluxes
are handled separately by selecting the first valid window.

## Why the floor matters

The [rejected build](rejected/counterexample.py) used 10⁻²⁴⁰. For two very
small but distinct positive SNRs the squared scores both rounded to the
smallest subnormal. Large inverse variances amplified the first rounding
error enough to skip the true second peak. The [old output](rejected/counterexample.log)
selected phase 0.0625 while Astropy selected 0.5625. The
[fixed output](raw/corrected.log) matches the Astropy phase and score.
Independent Rust and public Python tests retain this example. This is why
the test suite includes squared-score underflow even when the unsquared
values and the final products are all normal.

## An exhaustive finite family

[The finite test](../../../tests/test_transit_finite.py) enumerates all 3⁷
choices of zero, two or four unit fluxes at each of seven distinct phases.
The eighth group repeats the first. Each phase has four unit-weight samples,
the period is one and the box is exactly one eighth. Wrap overwrite therefore
preserves the phase contributions. The last padded window has zero weight.
For total K unit fluxes and x in a box the depth is `(K−x)/28 − x/4`.
Both objectives are maximized at the first smallest x. Distinct x values
give a depth separation of at least 4/7, well above binary64 error. The
constant cases have exact zero depth. The oracle evaluates the winning fields
in reference order and checks their bytes at eight identical trial periods
for both objectives, including ties. That is 4,374 searches per implementation.
This argument covers only the declared family. It does not generalize the
empirical byte comparisons to arbitrary fluxes, weights or processes.
