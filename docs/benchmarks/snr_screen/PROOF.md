# When can a box be skipped for depth signal-to-noise?

[Implementation](../../../rust/src/bls/unit.rs) ·
[Exact rational checks](bounds.py) ·
[Original likelihood argument](../bls_screen/PROOF.md) ·
[Scientific question](../bls_objective/METHOD.md)

The optimization answers whether a window could still tie or improve
the current score. An extra surviving window costs a full calculation.
A missed winner would change the answer. This argument concerns the
first maximum of **the same computed binary64 prefixes**. Comparisons
with Astropy's complete implementation are a separate empirical test.

## Inputs and shared bound

Use the [assumptions and derivation through the guarded difference](../bls_screen/PROOF.md#counts-and-cancellation)
from the likelihood filter. On Linux x86-64 the Rust caller requires
AVX2, FMA, the admitted floating-point mode, at least four widths,
unit weights and dense auxiliary storage for at most 8,192 bins.
The original time and phase fold, padding and prefix sums are unchanged.
Let `N` be the number of samples, `A` the largest absolute prepared flux,
and `U = N A`. We have `2 ≤ N ≤ 8192` and `1e-8 ≤ A ≤ 1e8`.
Take rounding to nearest, ties to even, gradual underflow, no traps,
correctly rounded elementary operations and square root, and the
[stated hardware bound on reciprocal square root](../bls_screen/PROOF.md#scope-and-arithmetic-assumptions).

For a window containing `w` points and `r = N − w` outside, the
[scalar scorer](../../../rust/src/bls.rs) requires both counts positive
and the outside average at least the inside average. Let `D` be the
binary64 difference of these computed averages. For all eligible windows
the centered, guarded difference `F` in binary32 obeys

```text
F ≥ D w r / N + 1e−6 U       |F| ≤ 12.1 U       0 ≤ D ≤ 15 U
```

The guard is absolute. It also covers cancellation, a zero dip and
very small individual measurements. No relative accuracy assumption
about a near-zero prefix sum enters this argument. Prefix counts,
their differences and `r` are exact integers in both formats. For
positive `w,r` the additional product `q = w r` satisfies

```text
1 ≤ q ≤ N²/4 ≤ 16,777,216 = 2²⁴ .
```

Every integer in that range is exactly representable in binary32.
The product uses `w × (N − w)`, with the subtraction first. Computing
`N w − w²` could lose this property. Invalid windows can have nonpositive
products. The filter clamps the reciprocal-root argument to at least
one. An invalid survivor still fails the original count check.

## Relating the score to the guarded comparison

Write `RN` for one binary64 rounding, `u = 2⁻⁵³` and `v = 2⁻²⁴`.
The score used for selection is computed in this order.

```text
h = RN(RN(1/w) + RN(1/r))
e = RN(sqrt(h))
S = RN(D / e)
```

The reciprocal terms, their sum and its square root are positive
normals. Bounding both reciprocals and their sum gives a factor between
`(1−u)²` and `(1+u)²` for `h` relative to `N/q`. Taking the square root
and rounding it again gives the same factor bounds for `e` relative
to `sqrt(N/q)`. If `S` can beat or tie an incumbent `B ≥ 1e−32` the
final division is normal too. Hence

```text
B ≤ S ≤ (1+u)/(1−u)² D sqrt(q/N) ≤ (1 + 1e−12) D sqrt(q/N).
```

The [filter](../../../rust/src/bls/unit.rs) retains a lane when
`left ≥ target`. The two sides use binary32 for the final comparison.
All intermediate target arithmetic before the conversion uses
binary64. The constant 0.999 also has one binary64 rounding.

```text
left   = RN32(F × VRSQRTPS(q))
scale  = RN(RN(0.999) / RN(sqrt(N)))
target = RN32(RN(B × scale))
```

For `B < 1e−32` the target is zero instead. The left side for an
eligible window is positive even at zero depth. Otherwise the target
exceeds `1e−34`. The left side exceeds `4e−18` because `U ≥ 2e−8`,
`sqrt(q) ≤ 4096` and `F ≥ 1e−6 U`. The maximum score is below `1e15`
using `sqrt(q/N) ≤ sqrt(N)/2 < 46`. Both sides are normal and well
below overflow on the relevant lanes.

The relative error bound of `VRSQRTPS` is `3/8192`. Even at its
least favorable value, we get

```text
left   ≥ (1−3/8192)(1−v) D sqrt(q)/N
       ≥ 0.99963 D sqrt(q)/N

target ≤ 0.999 (1+u)³ (1+v) / (1−u) B / sqrt(N)
       ≤ 0.999001 (1 + 1e−12) D sqrt(q)/N .
```

Thus an eligible window that could tie or improve must pass. A passing
lane still goes through the full binary64 score. The score returned to
Python never comes from the approximation.

## Keeping the first winner

Groups of 32 use four masks of eight lanes. A bitwise OR across masks
has an empty sign mask if and only if all four masks are empty because
each comparison lane contains either all ones or all zeroes. For a
nonempty group, concatenate the **four original masks** in increasing
order. Clear the least significant set bit after each exact check.
This visits eligible survivors in the same order as the scalar scan.
Test any remaining groups of eight in order. A partial group masks
already visited starts in the last full vector. A shorter entire range
uses scalar checks.

The incumbent can increase inside a group, which only reduces the
number of relevant windows. A valid zero score survives the initial
zero threshold. The exact scorer replaces a previously found peak
only on a strict increase. Applying the argument to each successive
group and duration proves the same first winner, score and fitted
parameters as the scalar scan on these prefixes. An empty set of
eligible windows stays empty and the original delegation applies.

## What can be checked automatically?

```sh
uv run --locked --no-sync python -m docs.benchmarks.snr_screen.bounds
cargo test --locked bls::unit::tests
uv run --locked --no-sync pytest -q tests/test_transit_unit_screen.py
```

The rational script checks the numerical inequalities, conditional on
the operation model and bounds above. On an admitted x86 processor the
native test checks the reciprocal-root error for **every integer** from
one through 2²⁴, a superset of all attainable positive count products.
It also checks every lane and tail position with incumbents immediately
around exact winners. Python differential tests compare the same-host
reference on adversarial and observed inputs.

These tests do not prove that every processor implements the assumed
rounding, that all phase folds agree with Astropy, or that a chosen
statistic recovers an astronomical period. Unsupported architectures,
weights, sizes and sparse grids follow their existing implementations.
The six fields unspecified by Astropy for a no-fit trial remain outside
the byte-equivalence claim.

## Differential check on Linux x86-64

On CPython 3.12.16 with Astropy 7.2.4, both objectives passed the
[seeded corpus](../bls_screen/stress.py) with seed 3902026. Each saw
8,192 grids with 172,808 periods. All seven fields were byte-identical
for 168,068 fitted periods. The remaining 4,740 periods had no fit,
spread across 360 grids. Rust declined each of those grids as a whole.
The stress tests resubmitted their fitted periods separately to check
the arithmetic. They also checked that the inputs were unchanged.

```sh
uv run --locked --no-sync python -m docs.benchmarks.snr_screen.stress
uv run --locked --no-sync python -m docs.benchmarks.bls_screen.stress
```
