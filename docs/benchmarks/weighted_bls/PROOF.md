# Screening dense boxes with unequal inverse variances

A smaller weight can change the fitted period. Rounding a weight in a
filter must never silently make that decision. This note proves a
one-sided test relative to a full scan of the **same binary64 bins**.
The optimized search scores every survivor with the original scorer.
Equivalence to a particular compiled Astropy and the complete Python
contract still require separate checks.

[Admission](../../../rust/src/bls/unit/weighted.rs) ·
[x86-64](../../../rust/src/bls/unit.rs) ·
[ARM64](../../../rust/src/bls/unit/arm.rs) ·
[Exact checks of the inequalities](bounds.py) ·
[Differential tests](stress.py)

## Domain and operation order

After Astropy has centered the fluxes and constructed inverse variances
[as in its BLS implementation](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/periodograms/bls/core.py#L280-L320),
write `A` for the maximum absolute prepared flux, `W` for the
**sequential binary64 sum** of the weights and `m` for their minimum.
All inputs satisfy [the original guards](../../transit-search.md).
For the additional filter require all of these conditions.

- Two to 8,192 samples, at most 8,192 bins including padding in the
  largest dense workspace and at least four durations. The public
  scope imposes a larger minimum sample count.
- `2⁻¹⁶ ≤ A ≤ 2¹²`, `1 ≤ W ≤ 2²⁶` and `m ≥ 2⁻¹⁸ W`. Positive finite
  weights. If all are one the [earlier filter](../bls_screen/PROOF.md)
  applies instead. Sparse workspaces have their own algorithm.
- Linux x86-64 with AVX2 and FMA or a supported ARM64 build with NEON.
  Use round-to-nearest ties-to-even, gradual underflow and no traps,
  no reassociation, no implicit contractions and correctly rounded
  conversions, division, square root, fused multiply-add and ordinary
  arithmetic. As before, workers check the floating-point controls.
  Assume they stay fixed throughout the search.

Let `u=2⁻⁵³` and `v=2⁻²⁴` be the two unit roundoffs. The absolute
error of rounding a real `z` is at most `u |z| + 2⁻¹⁰⁷⁵` or
`v |z| + 2⁻¹⁵⁰`, respectively. The symbols `RN` and `f` below denote
one rounding to binary64 and binary32. Use `U=A W`, between `2⁻¹⁶`
and `2³⁸`. Neither the time and phase calculation nor the order of
bin additions is changed. ARM retains the fused operations of the
[verified ARM wheels](../arm_timeseries/README.md).

## Bound the signed dip, including cancellation

A computed prefix consists of a flux sum `Sⱼ` and a weight sum `Pⱼ`.
The [padding argument](../bls_screen/PROOF.md#counts-and-cancellation)
allows at most three copies of any observation. No term passes through
more than `16,386` rounded operations in a prefix. With
`g=1/(1−16,386 u)` the ratio between an exact positive weight total
and its rounded sum is at most `g` in either direction. Thus
`0 ≤ Pⱼ ≤ 3.01 W`, `|Sⱼ| ≤ 3.01 U` and the computed total flux `T`
satisfies `|T| ≤ 1.01 U`. These bounds follow by summing absolute term
magnitudes, multiplying by `g²` and allowing the absolute underflow
terms. For a fused product with an accumulator the same bound applies
with one fewer rounding.

For two prefixes with difference denoted by `Δ`, the scalar code uses

```text
w = RN(ΔP)          r = RN(W − w)           y = RN(ΔS)
a = RN(y/w)         b = RN(RN(T − y)/r)     D = RN(b − a)
```

To win, `w,r ≥ 2⁻⁵²` and `b ≥ a`. In particular `w,r ≤ W`.
A window with no contributing samples has identical weight prefixes,
so any eligible window includes a positive contribution. Even after
subtracting the two prefix errors the weight before the final rounding
is at least `m − 4×10⁻¹¹ W`. This follows from the bound
`6(g−1)g W` on the two errors. This lower bound is for `w` only.
For `r` it would be wrong. Accumulating the same samples in another
order can leave a residual smaller than any input weight.

Consider `Cⱼ = (T/W) Pⱼ − Sⱼ` in real arithmetic, so `|Cⱼ| < 6.06 U`.
An exact relation, before rounding the divisions, is

```text
((T − y)/r − y/w) w r / W
    = (T/W) w − y − y (w + r − W) / W .
```

The final term matters because `w + r` need not equal `W`. It has
magnitude below `7 u U` since `|y| ≤ 6.03 U`. Rounding `ΔP` and
`ΔS` costs less than `4 u U` and `7 u U` respectively in these
units. After multiplication by `w r / W`, the errors in `a` and `b`
contribute less than `7 u U` and `15 u U`. The final subtraction
adds less than `15 u U`. Indeed `|T−y| ≤ 7.04 U` and each division's
denominator cancels before applying `w/W ≤ 1` or `r/W ≤ 1`.
The extra terms for gradual underflow, even if first scaled up by
`2⁵²` for a division and `2²⁶` for a weight, total below `2⁻⁹⁰⁰ U`.
In all,

```text
|D w r / W − ΔC| < 10⁻¹² U .
```

We store `f(FMA(RN(T/W), Pⱼ, −Sⱼ))`. The error before conversion is
below `10⁻¹² U` and the total error per prefix is below `3.7×10⁻⁷ U`.
In binary32 we subtract the two stored values and add a positive guard,
the binary32 conversion of the binary64 product `4×10⁻⁶ A W`. The
guard lies between `3.99×10⁻⁶ U` and `4.01×10⁻⁶ U`. Each of those two
binary32 arithmetic operations adds error below `12.2 v U + 2⁻¹⁵⁰`.
For the resulting signed dip `F`,

```text
|F| ≤ 12.2 U       F ≥ D w r / W + 10⁻⁶ U   for a possible winner.
```

The guard covers the absolute error even when the true difference of
two large prefixes is close to zero. A negative `F` precludes a win.
The signed square `f(F |F|)` preserves that sign except for rounding
to zero, which can only admit extra work.

## Round both weight factors down

Set `s=W/2¹⁹`. For each group of windows both vector implementations
compute these conservative factors. The common subtraction is explicit.

```text
z = f(f(Pend) − f(Pstart))
i = max(f(z − f(s)), f(m/2))
o = max(f(f(W − s) − z), 0)
```

The implementation actually computes `W − s` in binary64 before
converting to binary32. Allow its rounding in the bound. Since
`Pⱼ ≤ 3.01 W` and `|ΔP| ≤ 3.01 W`, the two conversions together and
the subtraction give `|z−w| ≤ (10v + 4u) W`. Each final subtraction,
the total conversion and the rounding of `W−s` together require
less than another `(6v + 4u) W`. This includes the rounding of `r`.
They fit within `(1−v) s`. Thus the first argument of the maximum
for `i` is no greater than `w`, and its second argument is also below
`w` by the minimum contribution bound above. Likewise `0 ≤ o ≤ r`.
The outside factor may be zero even for a valid window. Never try
to infer ineligibility from that zero.

For all windows `i ≤ 4 W` and `o ≤ 2 W`. In a nonzero product
`i ≥ 2⁻²⁰ W` and `o ≥ 2⁻²⁷ W`. For the latter bound, either the
subtraction is at least half the rounded total or its operands are
both binary32 numbers of magnitude at least `W/4`. Distinct such
numbers are separated by at least `2⁻²⁷ W`. Thus `q=f(i o)` and
`f(q o)` are normal or zero.

## Reject only windows that cannot tie

Let `B` be the incumbent, initially zero, and `H=D w r / W`. In
real arithmetic, a window with the indicated scalar score at least
`B` must satisfy

| Objective | Scalar score before rounding | Required lower bound for `H²` |
|---|---|---|
| likelihood | `w D² / 2` | `(2 B / W²) w r²` |
| depth SNR | `D / sqrt(1/w + 1/r)` | `(B² / W) w r` if `w+r=W` |

Account for rounding in those inequalities. For likelihood the two
products contribute a factor of at most `(1+u)²`. For SNR, the two
reciprocals and their sum underestimate the sum by a factor no worse
than `(1−u)²`. The square root can contribute a further factor `1−u`.
After the last division, squaring gives an upper factor
`(1+u)²/(1−u)⁴`. Allow another `1/(1−u)` for `W/(w+r)`.
If a rounded intermediate is subnormal in the score, then the
coefficient is below the small-value cutoff. Indeed the positive
weights lie between `2⁻⁵²` and `2²⁶`. They cannot amplify a subnormal
product or depth enough to reach the cutoff.

Compute `2 B / (W W)` or `(B B) / W` in binary64, and replace
values below `2⁻¹⁰⁰` by zero. Multiply by `1−2⁻¹²`, cap above at
`2³⁶`, then convert to binary32 to obtain `c`. Both cutoffs only
weaken rejection. The rounded scalar depth is at most `16 U / 2⁻⁵²`,
so none of the binary64 calculations can overflow. In binary32 the
largest signed square is bounded by `(12.2 U)² (1+v)`. The right
side is below `16 W³ (1+v)³ 2³⁶`. Both fit.

The filter tests `f(F |F|) ≥ f(c f(q o))` for likelihood or
`f(F |F|) ≥ f(c q)` for SNR. For a candidate that could tie or
improve, combine the bounds for the score, computed coefficient,
conversions and up to three binary32 products. Since `H² ≤ F²`,
an upper bound on the right is

```text
(1+u)⁸ / (1−u)⁶ × (1−2⁻¹²) × (1+v)⁴ × F² + 2⁻¹⁵⁰ .
```

The lower bound on the left is `(1−v) F² − 2⁻¹⁵⁰`. The difference
of the multipliers exceeds `0.0002`, which more than covers the two
absolute terms even at `F = 10⁻⁶ 2⁻¹⁶`. The [rational calculation](bounds.py)
checks these numeric inequalities. Hence every possible winner passes.

Finally, the scanner visits selected lanes in increasing start order
within each width, keeps the original width order and ignores already
tested lanes when loading a partial final vector. Very short tails can
use the scalar loop. A stronger incumbent acquired partway through a
batch cannot rescue a rejected window. The exact scorer accepts the
first eligible zero and replaces a winner only on strict improvement.
Induction over batches gives the same selection, including ties and
the absence of an eligible window. With no fit the whole call still
delegates to Astropy. Its unspecified fields for such periods are
outside our bytewise comparison.

## What remains empirical?

This is a conditional hand proof of the rejection rule. It assumes
the stated control flow, bounds, IEEE operations and compiler behavior.
Testing does not exhaust possible floating-point inputs or prove
equivalence of the entire Python and C implementations.

The [native tests](../../../rust/src/bls/unit/weighted.rs) cover
admission limits, start positions, adjacent scores, non-integral
weights, equal maxima, cancellation and padding. One test uses two
summation orders for exactly the same weights. Binary64 leaves a
positive residual of `16 × 2⁻⁵²`. Both sums convert to the same
binary32 value. The filter still presents the candidate to the scorer.

The [differential corpus](stress.py) uses 8,192 weighted grids
and both objectives, compares all seven returned arrays for defined
periods and checks the delegation of grids containing any no-fit
period. Its counts are observations on a particular installation.
No result from an emulator establishes a speedup.

On CPython 3.12.16 with Astropy 7.2.4 and NumPy 2.5.5 on Linux x86-64,
all seven fields matched byte for byte for **168,162 defined periods
per objective** out of 172,808. All 278 grids containing any of the
4,646 no-fit periods declined as a whole. For those grids we separately
compared all defined periods after removing the no-fit trials. This
tests the prepared kernel. [Public-call tests](../../../tests/test_weighted_bls.py)
also check the Astropy objects, masks, warnings, dispatch, state restoration
and 29 trials per band on each of 33 observed binaries.

To repeat the checks from the repository root with an optimized native build,

```sh
uv sync --locked
uv run --locked --no-sync maturin develop --release --locked
uv run --locked --no-sync python -m docs.benchmarks.weighted_bls.bounds
uv run --locked --no-sync python -m docs.benchmarks.weighted_bls.stress
uv run --locked --no-sync python -m pytest -W error tests/test_weighted_bls.py
```
