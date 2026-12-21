# Which operations can change when more lanes run together?

[Trial implementation](../../../rust/src/bls/unit/wide.rs) ·
[Original folding and scalar scoring](../../../rust/src/bls.rs) ·
[Machine checks of the margins](bounds.py)

The claim is conditional. For an admitted dense trial with a valid
best box, this filter yields the same winning width, start and scalar
fields as the ordered scalar Rust scan, under the arithmetic and
memory assumptions below. Neither the compiler nor the surrounding
software has been formally verified.

## Domain

The new code is confined to the ordinary Linux x86-64 AVX2 and FMA
domain with AVX-512F available to the OS and processor, Rust 1.89+
and the [existing dense screen](../../../rust/src/bls/unit.rs).
The trial wheel enables the candidate. The control wheel does not.
See Rust's [runtime feature checks](https://doc.rust-lang.org/stable/std/macro.is_x86_feature_detected.html),
[comparison masks](https://doc.rust-lang.org/stable/core/arch/x86_64/fn._mm512_cmp_ps_mask.html)
and [truncating conversion](https://doc.rust-lang.org/stable/core/arch/x86_64/fn._mm512_cvttpd_epi32.html).

Retain the time-series environment and shape checks. In particular,
assume round to nearest, ties to even, masked exceptions, gradual
underflow and no implicit contractions or reassociation. Model
operations as correctly rounded except where exactness follows.
The x86 phase and accumulation use separate multiplies and adds.
Assume normal memory, constant FP controls and processor support
throughout a worker. No cancellation relies on a relative bound
for a difference of nearly equal numbers.

## Folding eight observations

For either divisor `d`, the exact reciprocal is normal. The grid
uses step `1.5 × 10⁻⁸ < s ≤ 10⁶`, period `p > 10⁻⁶` and
`RN(p / s) ≤ 10⁶`. Thus the exact ratio is below 1,000,001.
Write `u = 2⁻⁵³`. Compute `v = RN(1/d)`, then
`L = RN(v (1 − 16u))` and `H = RN(v (1 + 16u))`.
The multipliers are exactly representable.

* `(1 + u)² (1 − 16u) < 1 < (1 − u)² (1 + 16u)`.
  Thus `L ≤ 1/d ≤ H`.
* For `0 ≤ x ≤ 10⁷`, monotonicity of rounding puts the result
  of the first division between `RN(x L)` and `RN(x H)`,
  including subnormal products. If the upper endpoint is strictly
  below the floor of the lower endpoint plus one, both floors
  agree. The floor and the next integer are representable exactly.
* Compute the residual with the same separately rounded multiply
  and subtraction. For a negative residual the order of the
  endpoints is reversed. Truncation towards zero is monotone in
  either case. Matching integers certify the bin.
* If either check is inconclusive in any lane, recompute **both**
  divisions for all eight lanes. This discards the speculative bins.
  The last zero to seven observations use the scalar code.

Even speculative conversions are in range. For either first-division
endpoint, allow `20u` relative error against the exact ratio plus
one minimum subnormal. Since `x/p < 10¹³`, both estimates differ
from the exact ratio by less than 0.023. Taking a floor adds less
than one. Rounding `c p` adds less than 0.002 periods for either
the provisional or replayed cycle count `c`. The rounded residual
has magnitude below `1.03 p`. Dividing by `s`, even with the
widened reciprocals, gives magnitude below 1,100,000. All values
fit signed 32-bit integers. The checked bin lookup still rejects
negative or out-of-range indices. The implementation scatters the
eight bin contributions **one at a time, in input order**. A
collision therefore never replaces or reorders a contribution.

## Why no winner can be skipped

For unit weights the threshold is the same signed-square expression
as in the [NEON proof](../arm_bls/PROOF.md#why-a-tie-must-survive).
The reciprocal-root approximation of the earlier x86 filter is
absent. Multiplying by a unit weight is exact. Thus both prefix
bounds apply to this x86 operation order. The guards and coefficient
function are shared. The proof covers each lane separately.
For general admitted weights the comparison uses the
[lower bounds on both weights](../weighted_bls/PROOF.md#round-both-weight-factors-down)
and the [weighted inequality](../weighted_bls/PROOF.md#reject-only-windows-that-cannot-tie).
The domain and constants for those two proofs apply separately.

Only the sign-preserving bound uses binary32. The test retains equality.
Neither the candidate's power nor its period or mask is obtained by
converting a reduced-precision trial. Each set bit triggers the original
binary64 eligibility and scoring code. Empty and overfull windows
remain ineligible. A shared incumbent for a group can only be weaker
than the best after considering some of that group. A rejection against
that weaker incumbent is safe throughout the group.

## Memory, order and state

Let `m = count − width > 0`. A mask at `i` loads 16 values from each
of `i` and `i + width` only when `i + 16 ≤ m`. The last right index is
then strictly below `count`. Concatenate masks at `i` and `i + 16`
by shifting the second by 16. Clearing the lowest set bit visits
candidates in strictly increasing order. After complete groups, if
`0 < m − i < 16 ≤ m`, form the mask at `m − 16`. A right shift of
`16 − (m − i)` discards all previous lanes, leaving starts `i…m−1`.
With fewer than 16 starts use the scalar scorer for all. No partial
vector load crosses the slice end. Unaligned loads in the fold read
complete eight-element chunks and store into a local array of eight
indices. All bin updates are checked separately.

The first eligible box is therefore retained on an exact tie. Width
order, prefix order, padding, worker partition, output ordering, no-fit
delegation and the Python scope are unchanged. No new buffer is
borrowed across a GIL release. The trial counter records visits inside
the dense branch. Its reads are outside the clock.

## Remaining obligations

Check actual AVX-512 execution against both scalar and AVX2 outputs,
especially with near-boundary phases, tied scores, cancellation,
unequal errors, padding and short tails. Verify Python behavior
against Astropy, including argument state, output layouts and warning
behavior. Measurements on a sampled grid cannot verify the other
trials or establish end-to-end survey speed. No-fit fields that
Astropy leaves unspecified cannot be compared byte for byte. The
existing dispatcher hands that call back to Astropy.
