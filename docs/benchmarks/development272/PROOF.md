# Which transit windows can be skipped?

This argument concerns the fast method of [Astropy 7.2.4](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/periodograms/bls/bls.c).
It starts with the [admitted arrays](../../transit-search.md#numerical-domain)
after Astropy has validated and centered them. We keep Astropy's finite
grid, even if a different grid might be a better detector. In particular
the [grid-free SBLS algorithm](https://arxiv.org/abs/2103.06193) addresses a
different optimization problem.

## Exact combinatorial argument

For a period `p` let `g = ceil(p/step)`, `q = oversample` and `N = g + q`.
The reference has bins 0 through N. Sample indices start at 1. The Rust
[implementation](../../../rust/src/bls.rs) uses a sparse representation
when `g >= 32 * samples` and `g > q`. The crossover is a tuning choice.
The remaining periods use a contiguous array. Periods can alternate
between paths within one call.

* Sort by (bin number, original row number). Both fields fit in 32 bits.
  The resulting additions in each bin follow the same row order as the
  reference, including repetitions, unsorted input and cancellation.
  A bin outside the allocated range declines the native request.
* The padding overwrites g through N−1 with bins 1 through q. Discard
  overwritten contributions, preserve bin N, and append copies of the
  relevant raw bins before summing. The source and destination ranges
  are disjoint because g > q. The dense path still uses forward writes
  when they overlap.
* Store a zero prefix, cumulative sums at occupied bins in ascending
  order and a sentinel at N+1. Adding a missing bin adds positive zero.
  The accumulator starts at positive zero and a zero sum is positive
  under round-to-nearest with gradual underflow. All nonempty weights
  are positive before accumulation. Even an occupied bin whose weight
  rounds away retains its position in this representation.
* Width w at start i uses the prefix difference between i+w and i,
  for 0 ≤ i ≤ N−w. The two-cursor scan visits zero and each next value
  where either prefix index changes. The minimum of the next left
  position and the next right position minus w is exactly that change.
  Simultaneous changes advance both cursors. The right sentinel stops
  the scan at N+1−w. Empty windows fail the weight check. Within each
  run the arithmetic operands are identical, so only the first start
  can win. This works for arbitrary duration order.
* With nondecreasing rounded widths, a second traversal can share the
  same prefix pair across widths. Let a and b be the first and last
  included positions and u and v their excluded neighbors (possibly
  0 and N+1). Exactly those positions are in the window if
  `u ≤ i < a` and `b ≤ i+w < v`. The integer intervals intersect
  exactly when `b−a < w < v−u`. The earliest start is then
  `max(u, b−w)`. For a fixed b, moving a to the left only increases
  the minimum width. A forward pointer finds the first listed width
  greater than b−a. If it is too large, no later width works.
  Every feasible pair is therefore scored at its earliest occurrence.
  Selecting by greatest score and then least (width, start) restores
  strict first-maximum behavior even when pairs are visited out of
  order. Duplicate rounded widths are indistinguishable. On exhausting
  a linear work allowance the partial winner is discarded and the
  two-cursor scan starts from scratch.

These statements prove equality of selected operands and tie order
conditional on equal bin and width calculations and ordinary arithmetic.
For K occupied bins after padding the sparse path stores O(samples + q)
entries. Sorting takes O(samples log samples). Both traversals together
cost O((K+1) × number of durations). The dense grid allocation only
covers periods using it. The worker cap includes both kinds of scratch.

## Dense windows and roundoff

The following bound applies only to Linux x86-64 AVX2 and FMA screening.
Fused operations apply solely to the rejection predicate. The ordinary
scalar score is still the only way to select a winner. Assume binary64
round-to-nearest, gradual underflow, correctly rounded elementary
operations, no reassociation, and unchanged hardware controls. Use
`fl` for rounding, with absolute error ≤ `2⁻⁵³ |z| + 2⁻¹⁰⁷⁴` for result z.

Write W,Y for the computed total weight and flux and w,y for the rounded
window differences. Only valid windows matter, so w and `r = fl(W−w)`
are at least machine epsilon. Put `x = w/W` and `m = fl(Y/W)`. In exact
arithmetic depth D satisfies

    w (1−x) D = w Y/W − y
    2 likelihood = w D²
    SNR² = D² / (1/w + 1/(W−w)) ≤ w D².

For incumbent s the program takes `B = 2s` or `fl(s²)`, caps it at 10¹⁴⁰
and sets values below 10⁻¹⁰⁰ to zero. With B zero no valid window is
rejected. Otherwise a valid window is skipped only for `L < R`, with

    h = |fl(fma(w,m,−y))|                 L = fl(h²)
    a = fl((1−10⁻⁷) B)
    b = fl(fl(fl(2.000001/W) B) + fl(fl(10⁻¹² m) m))
    R = fl(w fl(fma(−w,b,a))).

Here fma has a single rounding. Constants denote their stored binary64
values. A rejection implies R > 0 and x < 1/2. To see the latter, b is
at least `(2 + 9×10⁻⁷) B/W` even after rounding, and a < B.
The cancellation in a−wb cannot turn a negative value positive.

The following loose margins make the rounding argument explicit. Use
M = w|m|, and let d denote the actual scalar rounded depth.

1. The size limits give W ≥ 10⁻²⁰, weights below 10³⁷, absolute flux sums
   below 10⁶⁷ including padding, and |m| below 2×10³⁰. The last bound uses
   positive weights and |flux per sample| ≤ 10³⁰, with fewer than 2.1
   million input additions. Dividing by at least epsilon gives |d| below
   10⁸⁴. The scores, squared SNR, L and R stay finite. Nonzero B gives
   `Bw ≥ 2×10⁻¹¹⁶`. The slope contribution B/W is normal.
2. A scalar winner must have `w d² ≥ (1−10⁻¹²) B − 10⁻¹⁶⁰`.
   For likelihood this follows by rounding the two products after
   halving w. For SNR, `1/w` is normal, the rounded sum of reciprocals
   is at least `(1−2⁻⁵³)² / w`, and square root, division and squaring
   add fewer than ten more relative error units. A subnormal intermediate
   cannot produce the required score above the cutoff. Capping B only
   weakens the necessary condition.
3. Set `H = w(1−x)|d|`. The fused residual implies
   `|y| ≤ (1+10⁻¹⁴)h + M + 10⁻²⁰⁰`. Replacing m by Y/W changes its
   weighted value by at most `10⁻¹⁴ M + 10⁻²⁰⁰`.
   Expand the two divisions in `d = fl(fl(fl(Y−y)/r) − fl(y/w))`
   after multiplication by w(1−x). The outside term becomes
   `x(Y−y)` with at most five relative error units in its factors,
   including division by rounded r. The inside term becomes `(1−x)y`
   with at most two. Including the subtraction and bounding errors by
   the sum of magnitudes uses `x|Y| ≤ (1+10⁻¹⁴)M + 10⁻²⁰⁰`.
   Absolute underflow errors amplified by w or a reciprocal remain
   below 10⁻²⁰⁰. Thus `H ≤ (1+10⁻¹²)h + 10⁻¹² M + 10⁻¹⁸⁰`.
   Squaring with `2ab ≤ 10⁻⁹ a² + 10⁹ b²` and rounding h² gives
   `H² ≤ (1+10⁻⁸)L + 10⁻¹³ M² + 10⁻¹⁶⁰`.
4. Rounding a upward and both nonnegative contributions to b downward,
   then allowing two more roundings for the fused difference and final
   product, gives
   `R ≤ Bw(1−5×10⁻⁸−2x) − 5×10⁻¹³ M² + 10⁻¹⁶⁰`.
   Each coefficient has fewer than ten relative error units. Absolute
   errors here grow by at most two factors of 10³⁷.
   Combining this with L < R yields
   `H² < Bw(1−3×10⁻⁸−2x) + 10⁻¹⁵⁹`.
   But step 2 gives `H² ≥ (1−10⁻¹²)Bw(1−x)² − 10⁻¹⁶⁰`.
   Since `(1−x)² ≥ 1−2x` and Bw ≥ 2×10⁻¹¹⁶, these inequalities
   are incompatible.

This is a conditional arithmetic argument, without machine-checked
verification. It does not prove compiler behavior, full floating-point
status equivalence or the correctness of the upstream C implementation.
The [finite tests](../../../tests/test_transit_sparse.py) compare selected
inputs against the installed Astropy, including failures and state changes.
If any period has no valid model we delegate the entire call. Some of
Astropy's output slots in that case are unspecified. We check delegation
and restoration and make no claim about uninitialized bytes.
