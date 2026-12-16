# Equivalence obligations for phase folding and window traversal

The target is [Astropy 7.2.4 bls.c](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/periodograms/bls/bls.c)
after [public input handling](../../transit-search.md#numerical-domain).
The [Rust implementation](../../../rust/src/bls.rs) changes three steps.
The earlier arguments for [padding, dense screening](../development272/PROOF.md)
and [sparse windows and ties](../development278/PROOF.md) still apply
except where refined below.

## What the solver checks

```sh
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python docs/benchmarks/development283/prove.py
```

[The 18 checks](prove.py) first require satisfiable premises and then
an unsatisfiable negation. Unknown and timeout fail. Z3 reasons about
bit vectors, integer indices and real inequalities. These are conditional
results. The roundoff bounds and the correspondence between the algorithms
and the executed machine instructions require a separate argument.

### Vector folding

Let RN denote correctly rounded binary64 with gradual underflow, ties to
even, fixed controls, no reassociation or contraction in the fold. The
reference cycle is `floor(RN(t/p))`. Its phase is `RN(t − RN(p cycle))`.
The index is truncation toward zero of the phase divided by step and
rounded. This covers tiny negative phases from a rounded product.

For divisor D equal to period or step, set u = 2⁻⁵³ and m = 2⁻⁴⁹.
The domain implies 1.5624×10⁻⁸ ≤ D ≤ 1.0001×10¹² and p ≤ 1,000,001 step.
Thus 1/D and both widened reciprocals are normal. The constants 1±m
are exact. The solver checks

```text
(1 + u)² (1 − m) < 1 < (1 − u)² (1 + m).
```

Two roundings suffice for each reciprocal endpoint, so the true reciprocal
is bracketed. Multiplication by the same nonnegative time and monotonicity
of RN put the rounded division between the two rounded products, even
for subnormal results. For negative phase the order reverses. If the high
cycle endpoint is below the low floor plus one, the cycle is exact.
When both truncated bin endpoints agree the exact division gives the
same integer. A disagreement on either test replays both divisions in all
four lanes. Tail rows retain scalar division.

The speculative conversions must fit even on a replay. Three relative
roundings including the final product cost less than e = 3×10⁻¹⁵ with
the widening included. Add η = 10⁻³⁰⁰ for absolute underflow. For the
tentative or replayed integer cycle c, the exact product satisfies

```text
t(1−e) − p(1+η) ≤ p c ≤ t(1+e) + p η.
```

With 0 ≤ t ≤ 10⁷ and p > 10⁻⁶ this implies 0 ≤ c ≤ 10¹³, making c+1
exact. The solver bounds multiplication and subtraction errors by
u times each exact magnitude plus η. Either widened phase quotient then
has magnitude below 1,000,006, well inside signed 32-bit conversion.
The checked index still declines an out-of-range write.

### Occupied bins and ordered rejection

For at most 32,768 phase bins before padding, the direct map is used
when the ceiling is at least eight times the sample count and greater
than the padding. Larger grids use the previous 32-times cutoff and
sort. The new path implies at most 4,096 samples. The prior bound of
31,250 samples on sparse requests and the prefix pair budget still hold.

For position j the page, word in page and bit are the base-64 digits
of j. The model checks decoding, allocation bounds, order, idempotent
marking and that clearing the low set bit removes exactly that bit.
For every retained observation, the accumulator starts at positive zero
and receives the same additions in file order as sorting by position
then input ordinal. Repeated marks do not duplicate emissions. Draining
pages and words in order visits each marked position once. Taking each
value resets it to zero, including after early rejection. Induction over
calls therefore starts with an empty map even when the next period is
shorter. Both traversals discard the same overwritten positions before
the unchanged padding and prefix logic. The map requires at most 32,833
bins, 514 words and nine page masks, or 529,512 payload bytes per worker.
The worker limit includes this payload. Allocator and vector overhead
remain separate.

Dense screening collects four 4-bit groups. The lane permutation is
its own inverse. The solver checks all 16 bits, the full groups, the
remaining quartets and the scalar tail. Visiting surviving starts in
increasing order preserves strict first-maximum selection. A score
strictly below the incumbent at block entry remains below a later
incumbent. Screening more windows at once can admit extra scalar
evaluations. The earlier strict rejection lemma prevents dropping a tie.

### Nonpositive sparse residual

Use the [previous notation and bounds](../development278/PROOF.md#conditional-rounding-argument).
For eligible weights w and W−w put x = w/W, m = RN(Y/W), M = w|m|.
Suppose the rounded residual RN(RN(wm)−y) is nonpositive and the new
positive-part test rejects. Then its right side R is positive, hence
0 < x < 1/2 and T = Bw ≥ 2×10⁻¹¹⁶. For positive residuals the earlier
test is unchanged. At the disabled cutoff a rejection is impossible.

A positive difference between two finite binary64 values is at least
one subnormal unit. The sign implies y ≥ RN(wm). For g = y−wm this
gives g ≥ −10⁻¹⁴ M − 10⁻²⁰⁰ and |y| ≤ M + |g|. If the score could win,
the computed depth d is nonnegative. Multiply its two normalized fluxes
by w(1−x). Before rounding their difference is xY−y. The outside term
has magnitude at most x|Y| + x|y| and the inside at most (1−x)|y|.
Because x|Y| ≤ (1+10⁻¹⁴)M + 10⁻²⁰⁰, the
[division and subtraction budget](../development272/PROOF.md#dense-windows-and-roundoff)
of fewer than ten relative units per term, including the rounded
denominator, yields the following conservative signed bound. Replacing
xY by wm costs at most another 10⁻¹⁴ M + 10⁻²⁰⁰. Underflow contributions
remain below 10⁻¹⁸⁰.

```text
0 ≤ H = w(1−x)d ≤ −g + 10⁻¹³ (M + |y|) + 10⁻¹⁸⁰.
```

Z3 derives H ≤ 10⁻¹² M + 10⁻¹⁷⁰ and H² ≤ 2×10⁻²⁴ M² + δ, with
δ = 10⁻¹⁶⁰. Write Z = T(1−2x). Under the earlier analytical bound
R ≤ Z − 5×10⁻⁸ T − 5×10⁻¹³ M² + δ, the solver checks that R > 0
contradicts the necessary condition H² ≥ (1−2×10⁻¹²)Z − δ for a tie
or winner. Only the unmodified scalar score can update a maximum.

## Empirical coverage and remaining gaps

[The Rust tests](../../../rust/src/bls.rs) compare ordered changes,
repeated drains and both fold implementations. The [differential tests](../../../tests/test_transit_sparse.py)
include 4,096 mixed grid calls across two objectives, read-only inputs,
ties, collisions, neighboring floats, cancellation, all lane positions
and full-call fallback. [Public method tests](../../../tests/test_transit_search.py)
exercise validation, exceptions and scope restoration. Results for
periods with no valid window can contain unspecified C bytes. Require
whole-call delegation and compare defined objectives in that case.

These checks cover the pinned builds and modeled operations. They leave
open compiler lowering, floating-point flags and traps, untested CPU
dispatch, concurrent mutation, exceptional allocations, hidden Python
state and other Astropy versions. The timed checks cover selected
observations. They do not prove every notebook or astronomical result
equivalent for arbitrary inputs.
