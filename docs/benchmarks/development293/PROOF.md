# Gaussian segmentation parity

[Astropy's API](https://docs.astropy.org/en/stable/api/astropy.stats.bayesian_blocks.html)
describes measured values with Gaussian errors. We target
[the 7.2.4 implementation](https://github.com/astropy/astropy/blob/v7.2.4/astropy/stats/bayesian_blocks.py).
See [Scargle et al.](https://arxiv.org/abs/1207.5578) for the statistical
model and [Killick et al.](https://arxiv.org/abs/1101.1438) for pruning
in penalized change-point detection. The following argument concerns
the optimization implemented here.

## Exact argument

Take the positive binary64 weights `a` and weighted measurements `b`
already rounded by NumPy. For a half-open interval [i,j), write A and
B for their sums. The unpenalized fitness is F(i,j) = B²/(2A). For
i < j < k, the sum of the two separate fitnesses minus the combined
fitness is

    (A1 A2)/(2 (A1 + A2)) * (B1/A1 - B2/A2)² ≥ 0.

Let P[i] be the saved best score for the first i points, P[0] = 0.
The candidate C(i,j) = P[i] + F(i,j) − p pays prior p once.
If C(i,j) + p < P[j], then C(i,k) < C(j,k) at every later k.
Thus i can never win again. This also holds when the saved P values
are treated as given rounded constants. We only advance the left edge
of the search past consecutive strictly dominated starts. Leaving a
dominated start in the suffix costs time but cannot change a winner.
Time is quadratic in the worst case. Storage is linear.

## Floating-point obligations

The following bounds assume IEEE binary64 round-to-nearest with
gradual underflow, ordinary sequential NumPy reverse cumulative sums
and no reassociation or contraction. The Python entry checks the
runtime and uses Astropy for validation, sorting, cell edges, weight
calculation and prior choice. Each suffix starts at the same rightmost
sample as stock. Its two reverse sums see the same operands in the
same order. Negating before squaring does not change the result.
Multiplication by two agrees with halving then multiplying by four
for the admitted weights. Subtract the prior before adding the saved
score. The initial zero add can only affect the sign of a zero, which
cannot break a comparison. Equality replaces a later index during
the reverse scan, reproducing first-maximum selection.

A conservative absolute comparison budget can be obtained as follows.
Let e = 2⁻⁵², n ≤ 2,000,000, d = ne, E = Σ b²/a and M = 1 + np + E.
All sums in this paragraph denote real arithmetic on the supplied
coefficients. The native bounds are 10⁻³⁰ ≤ a ≤ 10³⁰, |b| ≤ 10⁴⁰
and 0 ≤ p ≤ 1000. In particular no intermediate approaches overflow.
Denote Σ |b| over an interval by L. Cauchy–Schwarz gives L² ≤ A E,
including for mixed signs.

* For either reverse sum the usual product of relative error factors
  differs from one by at most d, since (1 + e/2)ⁿ − 1 ≤ d.
  Thus |ΔA| ≤ d A and |ΔB| ≤ d L. Binary64 addition with an exact
  subnormal result is exact here. Using |B| ≤ L, perturbing both sums
  changes F by at most (3d + d²) E / (2(1 − d)). Rounding the square and
  quotient brings the absolute error below 4dM. Even n errors of one
  minimum subnormal amplified by 10³⁰ contribute less than 10⁻²⁸⁰.
* Each P is a chain of at most n disjoint blocks. Their exact F sum is
  bounded by E/2. Summing the fitness error bounds along a chain costs
  at most 4ndM, with nd < 0.00089. Rounding at most 2n additions and
  subtractions multiplies the absolute sum bound by at most 1 + 2d.
  Thus |P| < 2M. The two final operations for a candidate cost less
  than 6eM. Relative to the saved prefix, each computed C is within
  10dM of its real expression.
* The discard test involves three candidate evaluations, C(i,j),
  C(i,k) and C(j,k). Their total uncertainty is at most 30dM.
  Computing M uses positive terms and has relative error below 8d
  apart from negligible underflows covered by the unit in M. The
  implemented 128d times estimated M therefore exceeds 120dM.
  Two additions in the discard comparison cost less than 12eM.
  A successful strict test still rules out a rounded win or tie at k.
  Induction on the endpoint preserves each winner and predecessor.

These are conditional mathematical arguments. The Rust and NumPy
builds, compiler behavior and environment assumptions have empirical
checks, without a machine-checked equivalence proof.

### Independent checks

[Three solver queries](prove.py) check the split identity after clearing
positive denominators, the strict discard implication given the stated
error bounds and an analytic oracle for the largest admitted inputs.
Each checks that the premises are satisfiable and the negated conclusion
is unsatisfiable. The solver works over real arithmetic. The floating-point
error assumptions and their relationship to the executable remain separate.

The [boundary exercise](qualify.py) uses unit weights, alternating 0
and 1, and penalty 1/64. In a block of length m ≥ 2 with h ones,
splitting into singletons increases unpenalized fitness by
h(m − h)/(2m) ≥ (m − 1)/8. The extra penalty is only (m − 1)/64.
The singleton path has exact binary64 sums and scores at all tested
sizes. For any alternative last block both sums and the squared count
are exact. Division and the two following operations cost less than
10⁻⁸ in absolute error for m ≤ 2,000,000. The smallest strict margin
exceeds 0.1. Thus the N-slot backtracking rule predicts all returned
edges independently of the kernel.

[Recorded checks](limits.txt) compare this oracle with both Astropy and
Rastropy at 32, 33, 512 and 513 observations. At 1,999,999 and 2,000,000
only the oracle and Rastropy run. At 2,000,001 the check verifies dispatch
rejection without attempting Astropy's quadratic fit.

## Observable behavior and limits

* Astropy validates once. Its zero addition to x can change signed
  zeros before a duplicate-time exception. Its sorting of x leaves the
  sigma array in the supplied order. Use increasing times for scientific
  work. The output also mirrors the N-slot backtracking buffer, including
  replacement of the first internal boundary in a full singleton split.
* [Differential tests](../../../tests/test_measure_blocks.py) include
  ties, adjacent priors, cancellation, invalid inputs, output bytes and
  layout, caller mutation, warnings and scope lifetime. Independent
  [Rust tests](../../../rust/src/measure_blocks.rs) compare all prefix
  decisions with pruning disabled. They share score code and cannot
  independently establish arithmetic equivalence.
* This assumes stable dependencies and no concurrent mutation. Scoped
  class changes are visible to introspection. Thread schedules, warning
  source locations, floating-point sticky flags, tracing, allocation
  failures and concurrent changes to Python bindings are outside the
  guarantee. Empirical checks do not cover every array layout or dtype.
