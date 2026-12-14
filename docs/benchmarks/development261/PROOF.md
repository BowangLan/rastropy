# Pruning event-mode Bayesian Blocks

[Public contract](../../robust-statistics.md#bayesian-blocks-contract) ·
[Rust search](../../../rust/src/event_blocks.rs) ·
[Dispatch](../../../src/rastropy/stats/_events.py) ·
[Behavioral comparisons](../../../tests/test_event_blocks.py)

The reference is [Astropy 7.2.4](https://github.com/astropy/astropy/blob/v7.2.4/astropy/stats/bayesian_blocks.py).
[Scargle et al.](https://arxiv.org/abs/1207.5578) describe the
astronomical segmentation problem. [Maidstone et al.](https://arxiv.org/abs/1409.1842)
describe functional pruning. The inequalities and conservative interval
implementation below are specific to the event score. No restriction is
placed on the number of blocks or minimum block size.

## Exact-arithmetic argument

Use half-open index ranges. Let B(i) be the best penalized score through
the first i unique event times, B(0) = 0, and let p be the per-block
penalty. For the segment from i to j, let n be the sum of event counts
and T the difference of two entries in Astropy's block-length array.
For positive rates λ define

```text
Q(i,j,λ) = B(i) - p + n(1 + log λ) - T λ
B(j)     = max over i<j and λ of Q(i,j,λ)
```

The optimum of a positive-count block is at λ = n/T, with contribution
n log(n/T). A zero-count block attains zero at λ = 0 by continuity.
Positive counts at λ = 0 have value minus infinity.

Consider i < j < k. Subtracting Q(j,k,λ) from Q(i,k,λ) cancels the
common future portion. The difference depends only on i and j. With
r = n/T for the intervening segment, it is

```text
D(λ) = M - n (x - 1 - log x)
M    = B(i) + n log r - B(j)
x    = λ/r
```

For n = 0 the difference is B(i) − B(j) − T λ. For n > 0 and x ≤ 1,

```text
(x - 1)² / 2 ≤ x - 1 - log x ≤ (x - 1)² / (2x).
```

For x ≥ 1 the two bounds exchange roles. Integrate (s − 1)/s
between 1 and x, bounding the denominator by its two endpoints,
to obtain both inequalities. With u = M/n ≥ 0, solving the two
quadratics gives the following outer and inner intervals for D ≥ 0,
expressed in units of r.

```text
outer = [max(0, 1 - sqrt(2u)), 1 + u + sqrt(u(u+2))]
inner = [1 / (1 + u + sqrt(u(u+2))), 1 + sqrt(2u)]
```

A negative maximum has empty support. The linear case uses the exact
one-sided interval. At each new endpoint j, intersect every older
start's possible rates with its outer interval against j. For the new
start keep one connected union of the older starts' inner intervals as
forbidden rates. Merge overlapping intervals only. Discarding another
component can keep extra work alive. Bridging a gap would be incorrect.

If the outer intersection is empty, or is covered by the forbidden
interval, there is no rate at which this start can beat every competitor
on any later prefix. At the candidate's maximizing rate, a competing
start is already better. It can only improve on optimizing its own rate.
This reasoning uses earlier starts as witnesses even when a witness
later leaves the active set. Those starts remain valid alternatives in
the original maximization. Induction on j therefore preserves the
optimal score. The implementation uses a positive margin for strict
dominance, and defers uncertain traceback decisions to Astropy.

## Floating-point obligations

Integer prefix sums, subtraction and reverse cumulative sums agree
exactly under the 2⁴⁸ total-count limit. The Python path uses the
reference's sorted input and cell edges. Indexing those edges preserves
their bytes conditional on the same boundary indices. Summing all
rounded segment lengths would break additivity. The pruning argument
uses exact differences of the supplied binary64 endpoints and allows
error for the rounded difference used in each score.

The following engineering bounds are explicit assumptions. They are
not a machine-checked proof for every CPU, library or build.

* Assume standard nearest rounding, gradual underflow and finite
  intermediates. Positive durations must be at least 10⁻¹⁰⁰ and the
  span at most 10¹⁰⁰. The classifier requires ordinary NumPy error
  handling and checks the hardware controls.
* With ε = binary64 machine epsilon and F the computed block fitness,
  the candidate score error budget is its predecessor error plus
  ε(64(1 + n + |F| + p) + 8|B(i)|). This assumes the discrepancies in
  the two logarithms, their weighted products, addition and subtraction
  fit inside this allowance. We have no portable guarantee on all libm
  and NumPy vector implementations.
* For each endpoint the nominal maximum, its error and all other upper
  bounds determine an enclosing score error with an additional rounding
  allowance. If another upper bound reaches the winner's lower bound,
  mark this index ambiguous. A subsequent maximum depends on the score
  interval. Its traceback only needs the predecessor when the final
  path visits this endpoint.
* Let L be two plus the larger absolute log of the span and of
  max(1,total count) divided by the shortest cell. The comparison
  allowance is both predecessor errors plus
  512ε(1 + total count × L + p × number of cells). It must cover
  rounding of the two terminal blocks and the intervening block,
  including duration subtraction, rate, logarithm and recombination.
  Enlarge M for outer intervals and reduce M for inner intervals.
  The root computations use a further 128ε padding, including an
  absolute subtraction on the lower outer endpoint near zero.
  Formally bounding the full floating-point implementation remains open.
* An ambiguous recovered index or an all-split traceback delegates
  to the original fit on validated private arrays. This preserves
  Astropy's finite traceback buffer and avoids a second write to the
  caller. Reading an already validated copy a second time assumes the
  standard validator, priors and callbacks. Mutation of library internals
  or arrays during evaluation is outside this contract.

The search uses linear storage and can still do quadratic work when
pruning is ineffective. Original validation, unsupported conditions and
numeric fallbacks can require the full reference cost. A large input
is no guarantee of fast execution. If every input needs a formally
verified logarithm or traceback, use the reference backend.

## Finite checks

Rust compares every prefix score to a separate unpruned reverse-sum
implementation on 4,096 six-cell combinations of binary counts and
two widths, at three priors. It also checks 600 longer generated arrays
and priors, preserving the earliest maximizing index when unambiguous.
These checks use the same system logarithm. The Python checks use
the actual Astropy implementation to compare exact edge data, array
state, input mutations, warnings and exceptions. They cover near-ties,
zero counts, extreme gaps, duplicates, custom fitness, scopes, forced
delegation and changed callbacks. The two-million-row regression has
213 distinct timestamps. It does not validate a quadratic reference
search over two million distinct times.
