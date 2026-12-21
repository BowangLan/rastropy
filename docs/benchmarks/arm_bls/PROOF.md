# Can the ARM64 filter change an eclipse peak?

[Implementation](../../../rust/src/bls/unit/arm.rs) ·
[Exact checks of the constants](bounds.py) ·
[Unchanged binary64 scorer](../../../rust/src/bls.rs)

For an admitted dense grid, a discarded window cannot tie or improve
the current maximum of the scalar Rust computation under the assumptions
below. That is the claim proved here. Equivalence of the entire program
to each Astropy binary, the compiler output and the processor behavior
still require differential testing.

## Scope

Require the existing time-series checks on Linux or macOS ARM64, the
verified Astropy wheel, default floating-point controls in every worker,
unit weights, at least four durations, 2 to 8,192 samples, largest
absolute prepared flux `A` in [10⁻⁸, 10⁸] and at most 8,192 positions in
the dense workspace including padding. The two auxiliary binary32
arrays cost at most 64 KiB per worker. That cost enters the existing
64 MiB worker limit. The search retains the scalar path for other
weights and grids outside these limits. Sparse periods retain their
existing algorithm.

Use round-to-nearest with ties to even, gradual underflow and correctly
rounded arithmetic, conversions, square root and explicit fused
multiply-add. No implicit contractions, traps, fast math or changes
to the floating-point environment. As in the [original argument](../bls_screen/PROOF.md#scope-and-arithmetic-assumptions),
write `u = 2⁻⁵³` and `v = 2⁻²⁴` for binary64 and binary32 unit roundoff.
Use the absolute underflow allowance until a normal range is established.

ARM64 still uses fused operations for the time fold and phase. For
weight one, a fused accumulation has the exact real product `y × 1 = y`
and one binary64 addition rounding. The count, padding, sum order,
baseline subtraction and width order are unchanged. The same
[prefix and absolute cancellation bounds](../bls_screen/PROOF.md#counts-and-cancellation)
therefore apply up to the guarded binary32 difference. The instruction
for approximate reciprocal square root in the older argument is never
used in this filter.

## Why a tie must survive

Let `N` be the number of measurements, `U = N A`, `w` the number
inside a window and `r = N − w`. For a window the scalar code can accept,
`w,r ≥ 1` and computed binary64 depth `D ≥ 0`. Let `F` be the
[binary32 prefix difference after adding the guard](../bls_screen/PROOF.md#the-binary32-test-has-a-one-sided-margin).
The shared prefix argument gives

```text
F ≥ D w r / N + 10⁻⁶ U     |F| ≤ 12.1 U     D ≤ 15 U
```

The count subtraction and `q = w r` are exact for every valid window
because `q ≤ N²/4 ≤ 2²⁴`. Suppose its scalar score equals or exceeds the
best score `B` known before a group of up to 16 starts. With `RN`
denoting one rounding in the indicated precision, define

| Objective | Numerator V | Denominator H | Factor K | Upper bound on V if the score can win |
|---|---|---|---|---|
| Likelihood | `2 B` | `N²` | `q r` | `D² w (1+u)²` |
| Depth SNR | `RN64(B²)` | `N` | `q` | `D² q/N × (1+u)³/(1−u)⁴` |

For likelihood, `w/2` is exact and the score uses two rounded
multiplications. For SNR, the two reciprocals, sum and square root
give a computed denominator at least `sqrt(N/q) (1−u)²` by the
[SNR derivation](../snr_screen/PROOF.md#relating-the-score-to-the-guarded-comparison).
Include the final division rounding, square the resulting bound,
and include one more rounding in `V`. These relative bounds are needed
only if `V ≥ float64(1e-26)`. In that case the scoring products or
quotient relevant to a possible tie are normal. For example, in the
likelihood case a subnormal first product followed by multiplication by
`D ≤ 15 U < 1.3 × 10¹³` would be far below that cutoff.

For either row `V K/H ≤ (D q/N)² (1+10⁻¹²)`. The implementation uses
a zero threshold for smaller `V`, including underflow to zero. Every
eligible window then passes. Otherwise it uses the exact shrink factor
`m = 1 − 2⁻¹²` and compares

```text
β     = RN32(RN64(RN64(V / H) × m))
left  = RN32(F × abs(F))
right = RN32(max(1, RN32(K)) × β)
keep if left ≥ right
```

For valid windows the clamp leaves the rounded factor unchanged.
The left side is positive and at least `(1−v)(D q/N)²`. It is normal
even at `D = 0` since `10⁻⁶ U ≥ 2 × 10⁻¹⁴`. A positive coefficient
exceeds `10⁻³⁵` even at the largest denominator. The right side is
bounded above by

```text
(D q/N)² (1+10⁻¹²) (1+u)² m (1+v)³
          < (D q/N)² × 0.999757        when D > 0.
```

Here the two binary64 roundings are the division and shrink. The three
binary32 roundings are the coefficient conversion, the extra likelihood
factor and the final multiplication. This upper multiplier is strictly
below `1−v`. Zero depth cannot tie any positive score. The guard protects
a tie at zero even when the original flux contains very small values.

For range checks, both numerators stay below `2 × 10³⁰`. Even in
invalid windows, `0 ≤ w ≤ 3N` and `|r| ≤ 2N` from the padded prefix
bounds. Hence the positive clamped factor divided by `H` before rounding
is at most `12 N` for either objective. Both products are below `2¹²⁷`
in magnitude, including all rounding margins. Invalid counts can pass
the vector test. The unchanged scorer rejects them.

## Order and state

The [NEON comparisons](https://doc.rust-lang.org/core/arch/aarch64/fn.vcgeq_f32.html)
test four starts at once. Four such groups can share an older threshold
because the incumbent never decreases. Each true lane gets a distinct
power of two. Their [horizontal sum](https://doc.rust-lang.org/core/arch/aarch64/fn.vaddvq_u32.html)
cannot carry between bits or overflow. Clearing the lowest set bit after
scoring visits starts in ascending order. Every remaining group of four
uses the same rule. At most three final starts use the scalar scorer.
Only that scorer replaces the winner, on a strict improvement after
the first eligible window.

For the vector reads, `i + 4 ≤ n − width` guarantees the four starting
and ending prefixes fit in the allocated slices. Independent periods
still return in input order. With no eligible winner the kernel still
declines the entire call. Astropy leaves some result slots unspecified
in this case. We test the decline and the valid subgrid separately.

These checks do not establish bitwise agreement across operating systems,
equivalence under other rounding modes, changes to sticky hardware
exception flags, behavior during concurrent mutation or resource failure,
or agreement with a physical eclipse model.
