# Why screening a window cannot lose the first maximum

The [Rust filter](../../../rust/src/bls/unit.rs) answers one question
about a dense, unweighted box least squares (BLS) search. Could this
window still tie or beat the incumbent? It may answer yes too often.
Every yes goes through [the existing binary64 score](../../../rust/src/bls.rs),
with the same bins and the same iteration order. This argument proves
a property of the filter relative to that score under the assumptions
below. Agreement with the Astropy C implementation is a separate
empirical check.

## Scope and arithmetic assumptions

* The prepared inputs have finite values. All inverse variances equal
  one, the objective is likelihood, there are at least four durations,
  the number of observations `N` is between 2 and 8192, and every dense
  workspace has at most 8192 bins, including padding. Let `A` be the
  maximum absolute prepared flux and `U = N A`. Admission requires
  `1e-8 ≤ A ≤ 1e8`. Public dispatch imposes additional restrictions.
  Each worker gets two auxiliary binary32 arrays, at most 64 KiB in
  total, included in the worker memory limit.
* This path requires Linux x86-64, AVX2, FMA and ordinary round-to-nearest
  arithmetic with ties to even, masked exceptions and gradual underflow.
  Workers check the floating-point environment. Assume it stays fixed,
  no fast math, no implicit contraction, and correctly rounded basic
  operations, square root, explicit fused multiply-add and conversions.
  Write `RN` for one rounding to the precision in use. In each operation
  with exact real result `x`, use the absolute bound
  `|RN(x) − x| ≤ u |x| + η`. Use `(u, η) = (2⁻²⁴, 2⁻¹⁵⁰)` for binary32
  and `(2⁻⁵³, 2⁻¹⁰⁷⁵)` for binary64. Tiny inputs and exact cancellation
  are allowed.
* On positive normal counts, take the relative error of `VRSQRTPS` to be
  at most `1.5 × 2⁻¹²`. See the [AMD64 manual, vol. 1](https://docs.amd.com/api/khub/documents/sfvvekC9mDflu6vd3R0NXA/content#page=240)
  and [Intel instruction reference, RSQRTPS](https://tc.gts3.org/cs6265/2024-fall/refs/intel64.pdf#page=1437).
  A native test also checks this on every possible positive integer
  prefix count on the test processor.
* The existing fold, binary64 prefixes, bin padding and total are the
  inputs to the argument. Sparse periods, other weights, other objectives
  and other architectures continue through the previous paths.

## Counts and cancellation

The step is the minimum duration divided by the integer oversampling
factor `h ≤ 64`. Each period is strictly longer than every duration.
The rounded quotient `period / step` may equal `h`. It is greater than
`h − 1` even after two binary64 roundings. Hence `wrap = ceil(period / step) ≥ h`.
The forward copy into bins `wrap … wrap + h − 1` can read its own first
copy once if `wrap = h`. No observation occurs more than three times in
any prefix, even when an input bin is overwritten. Prefix counts `cⱼ`
are integers in `[0, 3N]`. They, their differences `w`, and `r = N − w`
are exact in both precisions. The scorer ignores any window with
`w < 1` or `r < 1`.

Let `T` be the computed total flux and `Sⱼ` a computed prefix flux, both
binary64 values treated as real numbers. Each term goes through at most
`N + 8192` additions. Applying the rounding bound per addition gives
an amplification below `1 / (1 − 16384 u)`. Fewer than 32768 terms of
additive rounding error, including copies, are negligible even relative
to `U ≥ 2e-8`. Thus `|T| ≤ 1.01 U` and `|Sⱼ| ≤ 3.01 U`. No bound relative
to a possibly tiny *sum* is required.

Define the following real numbers, using the actual computed inputs.

```text
Cⱼ = (T / N) cⱼ − Sⱼ                        |Cⱼ| ≤ 6.04 U
L  = Cend − Cstart = w T / N − (Send − Sstart)
```

For a valid window the binary64 scorer computes these quantities in order.

```text
y = RN(Send − Sstart)
a = RN(y / w)
b = RN(RN(T − y) / r)
D = RN(b − a)
P = RN(RN((0.5 w) D) D)
```

An eligible window has `b ≥ a`. The key bound is
`|D w r / N − L| ≤ 1e-12 U`. To see why, the error in `y` is below
`7 u U`. Use `|y| ≤ 6.03 U` and `|T − y| ≤ 7.04 U`. Before rounding,
`((T − y) / r − y / w) w r / N = w T / N − y`. After multiplication by
`w r / N`, the absolute errors in `a` and `b` contribute less than
`7 u U` and `15 u U` respectively, since `w/N` and `r/N` are at most
one. The final subtraction contributes less than `14 u U` in these
units. The sum is below `43 u U` in binary64. The slack covers additive
underflow terms even if multiplied by `N`. These bounds also give
`|D| ≤ 15 U`.

## The binary32 test has a one-sided margin

The filter forms each auxiliary prefix with a binary64 division, a
single binary64 fused multiply-add and a conversion to binary32.
Write `C′ⱼ` for this stored prefix. The first two errors combined are
below `1e-12 U`. Rounding a value of magnitude at most `6.041 U` to
binary32 then gives `|C′ⱼ − Cⱼ| < 3.7e-7 U`. Subtracting two such
values and adding the guard each cost less than `7.4e-7 U`, since the
magnitude before either rounding is below `12.1 U`. The guard is
`g = float32(4e-6 × A × N)` and lies in `[3.99e-6 U, 4.01e-6 U]`.
Consequently

```text
diff = RN32(RN32(C′end − C′start) + g)
     ≥ D w r / N + (3.99e-6 − 2 × 3.7e-7 − 2 × 7.4e-7 − 1e-12) U
     ≥ D w r / N + 1e-6 U .
```

Let `B` denote the incumbent score at the start of a batch. When
`B < 1e-32` the threshold is zero and every eligible window survives.
Otherwise the filter compares the following quantities, using greater
than **or equal**.

```text
left  = RN32(diff × VRSQRTPS(max(1, w)))
t     = RN32(sqrt(B) × (sqrt(2) × 0.999 / N))    # binary64 before conversion
right = RN32(r × t)
```

For an eligible window `diff ≥ 1e-6 U`. Even with the smallest `U` and
largest `w`, the left product exceeds `1e-16`. The threshold for
`B ≥ 1e-32` exceeds `1e-20`. There is no overflow either. The depth
bound gives `B < 7e29`, `diff < 12.1 U` and both compared products have
magnitude below `1e20`. The reciprocal square root error and one product
rounding give `left ≥ 0.99963 D √w r / N`. Binary64 evaluation and the
two binary32 roundings give `right ≤ 0.999001 √(2B) r / N`. If `P ≥ B`,
both multiplications producing `P` are normal and
`√(2B) ≤ (1 + 1e-12) D √w`. Hence `left ≥ right`. A rejection cannot
remove a tie or an improvement.

## Order, failures and limits of the claim

A batch uses a snapshot of a nondecreasing incumbent. A later improvement
can only make previously rejected windows less competitive. The low bit
of each mask is visited first. The final partial vector overlaps the
preceding vector and excludes exactly the starts already visited.
Fewer than eight positions are handled scalarly when the whole width
is that short. Widths remain in caller order. The first eligible window
survives even for zero depth and the exact scorer changes the winner
only on strict improvement. By induction the final winner, error,
depth, time and score are identical to a full scalar scan of those
same prefixes. With no eligible window the original delegation remains
in force. No undefined Astropy output bytes are asserted equal.

This is a hand argument, conditional on the stated arithmetic and the
implementation matching these expressions. It does not establish the
equivalence of the folding operation, the public Python dispatch,
all processors or the underlying astronomical model. In particular
the filter never converts a trial period, trial frequency or observation
time to binary32. See the separate [frequency experiment](../bls_precision/README.md)
for the effect of rounding that input.

## Verification

The [rational checks](bounds.py) evaluate the error budget with exact
fractions, including the minimum margin at a tie. The operation counts,
normalization, compiler behavior and hardware error bounds remain
assumptions or hand arguments. The seeded stress run on Linux x86-64
with CPython 3.12.16, NumPy 2.5.5 and Astropy 7.2.4 checked all seven
arrays at **83,570 valid periods** in 4,096 cases. There were 2,466
periods with no fit. Each of the 188 affected calls was declined by the
native kernel. Counting those periods gives 86,036 in all.

The native tests compare scalar and vector paths, cancellation, extrema,
each possible tail position and all processor reciprocal count errors.
The [Python tests](../../../tests/test_transit_unit_screen.py) exercise
both sides of admission limits, unusual padding, invalid durations,
rounded-duration failures, mask selection, aliases, exact array bytes,
metadata, interleaved grids and restoration. [Stress cases](stress.py)
exercise the prepared call independently of the public adapter. For a
partly undefined result they check whole-call delegation and repeat
the valid subset. Their literal seed and case index recreate a failure.

```sh
uv run --locked maturin develop --release --locked
uv run --locked --no-sync pytest --portable -q tests/test_transit_unit_screen.py
uv run --locked --no-sync python -m docs.benchmarks.bls_screen.bounds
uv run --locked --no-sync python -m docs.benchmarks.bls_screen.stress
cargo test --locked bls::
```
