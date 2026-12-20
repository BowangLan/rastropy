# When can a Gaussian block start be removed?

The [adaptive solver](../../../rust/src/measure_blocks.rs) starts with
the [reverse scan](../development293/PROOF.md). On long stretches
without changes, that scan can keep almost every start. An independent
[forward pass](../../../rust/src/measure_blocks/functional.rs) tries to
rule out more starts using the set of means that could make each one
optimal. This is a conservative variant of [functional pruning in optimal
partitioning, Maidstone et al. (2017), sections 4–5](https://doi.org/10.1007/s11222-016-9636-3).
The [reference](https://github.com/astropy/astropy/blob/v7.2.4/astropy/stats/bayesian_blocks.py)
uses reverse sums. Forward scores can differ in their last bits.
Only certified indices on the final path may be used.

## Claim and assumptions

For the admitted Gaussian coefficients and prior, under the arithmetic
assumptions below, a successful forward pass returns the same sequence
of *selected indices* as the reference. No claim of equality is made
for the temporary scores, the number of operations, or a prefix marked
unresolved. The rest of the implementation reuses the existing Astropy
input handling and the original index-to-edge mapping.

The existing fast path checks lengths, types, runtime and floating-point
controls. Write `a` and `b` for the positive weights and weighted
measurements *after* conversion to binary64. The assumptions here are

* `1,024 ≤ n ≤ 2,000,000`, `1e−30 ≤ a ≤ 1e30`, `|b| ≤ 1e40` and
  `0 < p ≤ 1,000`, where `p` is the finite prior Astropy selects.
* IEEE binary64 round to nearest, gradual underflow, correctly rounded
  basic operations and square root, sequential sums, no contraction,
  excess precision or reassociation. In particular, both reverse
  cumulative sums in the reference follow observation order from the
  right, with fitness, prior subtraction and prefix addition in that
  order. Negating the signed sum before squaring preserves the fitness.
* Stable input buffers and bindings, sufficient memory, and the
  [existing scope and validation assumptions](../development293/PROOF.md#observable-behavior-and-limits).
  Sticky exception flags and profiling the internal arithmetic are
  outside the contract.

The reverse path handles shorter series, zero penalties and inconclusive
forward attempts. A return from the Rust entry point can use either
algorithm. The dispatch label `rust` identifies the implementation
language and does not distinguish the two.

## Exact restriction on means

On `[i,j)` let `A = Σa`, `B = Σb` and define

```text
Q(i,j,m) = m B − m² A / 2
F(i,j)   = max_m Q(i,j,m) = B² / (2 A)
loss(m)  = F − Q = A (m − B/A)² / 2.
```

Write `R[i]` for the **actual rounded reference maximum** at prefix
`i`, with `R[0] = 0`. Compare starts `i < j` at a future endpoint
`k > j`. At a fixed mean, the contribution from `[j,k)` cancels.
The difference, before terminal rounding, is

```text
Δ − loss(m),   Δ = R[i] + F(i,j) − R[j].
```

The prior cancels too. For `i` to win, this difference must be at least
zero within rounding at its own exact optimal mean `m = B(i,k)/A(i,k)`.
Indeed the competitor can do at least as well as using that same mean.
For `j` to win, the difference must be at most zero within rounding at
its own optimal mean. These are necessary conditions, including ties.

We intersect the older start's possible interval with an outer interval
for each subsequent challenger. For the new start we keep one connected
interval of means on which an older start strictly dominates it. We
can extend that exclusion with any overlapping inner interval. A gap
between disjoint intervals must stay open. A candidate dies only when
its possible interval is empty or wholly excluded. Each candidate has
a single optimal mean for any particular future endpoint, so all of
the necessary conditions have to hold together. A comparison remains
valid even if its challenger later disappears from the active set.

## Bounds for the computed intervals

All quantities in the following definitions are real unless marked
as computed. Set `e = 2⁻⁵²` and `d = n e < 4.45e−10`. Over the full
input define

```text
E = Σ b²/a
H = range of all prefix sums of b, including zero
r = max |b/a|
C = min(E, H r)
S = 1 + p + C + sqrt(p E) + 10⁻⁶ E.
```

At prefix `j` use `M` equal to the larger of the computed scale and
the largest absolute forward maximum through `j`. This scale never
decreases. It is at least `S` under the stated assumptions. To see
this, for length `l` let `h = l e`. The relative error bound for
positive sequential sums is at most `h` since `(1 + e/2)^l − 1 ≤ h`.
The absolute error for a signed sum is at most `h Σ|b|`. The code
adds `4 d` times the computed full `Σ|b|` to the observed prefix range
to cover both endpoints. The positive sums for `E` and `Σ|b|`, division
for `r` and remaining products, square root and additions perturb the
two candidate bounds by less than `32 d` relatively, apart from
underflows. The factor 1.01 on the whole expression dominates these
errors. The unit in `S` covers underflows. The largest energy is at
most `2e116`. An underflow in a square loses at most one minimum
subnormal per term before division by at least `1e−30`. Even after
summing two million terms the absolute loss is below `1e−280`.

### Fitness and prefix scores

For a block of length `l` let `L = Σ|b|` in the block. Then
`L²/A ≤ E` by Cauchy–Schwarz. Also `|B|L/A ≤ C` since
`|B| ≤ H` and `L/A ≤ r`. Thus `F ≤ C/2`. In either summation order,

```text
|Â − A| ≤ h A,   |B̂ − B| ≤ h L
|B̂²/(2Â) − F| ≤ (3 h C + h² E) / (2 (1 − h)).
```

Since `d E ≤ 0.000445 M`, rounding the square and quotient brings the
fitness error to less than `4 h M`, including the tiny underflow term.
This is where the range bound helps on long, centered light curves.

Write `V[i]` for the forward maximum. Inductively assume
`|V[i] − R[i]| ≤ 16 i e M` and that every possible reference winner
remains active. Then `|R[i]| ≤ 2 M`. In each evaluation, the two final
rounded operations together cost less than `4 e M` in absolute error,
using `F ≤ M/2`, `p ≤ M` and the bounds on the prefix. A forward
candidate and its reference counterpart therefore differ by at most

```text
(16 i + 8 (j − i) + 8) e M ≤ 16 j e M.
```

Taking maxima preserves this bound even if two candidates exchange
places. It holds initially at zero. The discard argument below ensures
the active-set premise at the next endpoint. Start zero need not
remain active. All bounds for future comparisons at this step use
only `R[i]` and `R[j]` and the global block bounds, so a later increase
of `M` does not invalidate a past exclusion.

### Margins and roots

Use `U = d M` at the current step. For start `i` with computed forward
candidate `v`, the code uses `z = fl(fl(v − V[j]) + p)`. Then
`|z − Δ| ≤ 36 U`. The two prefix errors cost at most `16 U` each and
the two operations cost less than `4 U`. Each future terminal block
contributes at most `8 U` relative to its saved reference prefix.
Consequently an older winner requires `loss ≤ z + 52 U`, and a
newer winner requires `loss ≥ z − 52 U`.

The guard `g = 128 U` must stay below `p`. The computed outer radius
uses `T = fl(z + g)`, and the inner radius uses `T = fl(z − g)`
only for `z > g`. Rounding the guard and adding or subtracting it
costs less than `4 U`. When the outer margin is negative, an older
win is impossible. Otherwise the code uses

```text
center = fl(B̂ / Â),    radius = fl(sqrt(fl(2 T / Â))).
```

For either radius, `T ≤ 2 p` since `v ≤ V[j]`. Let
`X = sqrt((1 + p + E)/A)`. The computed center is within `4 d X`
of `B/A` using `L/A ≤ X` and the two sum bounds. The computed radius
is within `4 d X` of `sqrt(2 T / A)` by the same weight bound and
the two rounded operations. Adding or subtracting to form an endpoint
costs at most another `2 d X`. These are absolute bounds even at
cancellation. A quotient underflow before a square root contributes
less than `1e−150`, negligible compared with `d X`, since
`A ≤ 2e36`. No endpoint needs a relative accuracy assumption near zero.

Where a comparison radius exists, both corresponding exact radii
are at most `2 sqrt(p/A)`. Their squared difference in magnitude is
at least `2 (128 − 4 − 52) U/A`. Dividing by the sum of the radii
gives a gap of at least `36 d M / sqrt(p A)`. This exceeds `10 d X`
because `M ≥ 1 + p + sqrt(p E) ≥ sqrt(p (1 + p + E))`. Hence the
outer interval contains every possible old winner, and the entire
closed inner interval strictly excludes the new one. Exact ties are
never resolved by these interval endpoints.

### Traceback and the constant-series shortcut

If the best computed score exceeds the second by more than the
guard, the reference winner is unique. The two scores' errors are at
most `32 U` together. Otherwise the predecessor is marked unresolved.
If traceback visits any unresolved prefix we discard the whole attempt
and resume the paused reverse solution at its original endpoint.
No partial proposal is mixed with exact scores. Astropy's leftmost
tie and its N-slot boundary buffer, including the all-singleton case,
are preserved.

One additional check can return all-zero predecessors. In exact
arithmetic `E/2 − F(0,n)` is the maximum possible unpenalized gain
over one block. The residual cannot decrease when additional points
are appended. Thus it bounds the gain for every prefix. Use the larger
scale `M₀ = 1 + p + E` here. The computed gain is within `8 d M₀`.
By induction if earlier prefixes use one block, each challenger has
just two blocks. Comparing those two blocks with one costs at most
`24 d M₀` from the three terminal evaluations. The strict test against
`p` uses `128 d` times the computed `M₀`, leaving more than enough
margin for these errors and the guard calculation.

## What has been checked?

[Eight real-arithmetic queries](prove.py) check the fixed-mean identity,
the error propagation inequality, separated winners, both dominance
conditions, the unsplit test, the endpoint gap and the interval union.
They require satisfiable premises and an unsatisfiable negated claim.
They do not verify compiled code or prove the numerical premises.
[Rust tests](../../../rust/src/measure_blocks/functional.rs) compare
every certified predecessor to an unpruned reverse scan on finite
families, including nearly tied scores and extreme weights. These
share score operations with the implementation. The independent
[Python comparisons](../../../tests/test_gaussian_pruning.py) use the
installed reference, including its validation, input mutation, edge
array ownership, shape, dtype and byte representation.

The initial reverse scan attempts a proposal at most once, when its
active suffix reaches 384 points in the first half of a series with
at least 1,024 points. A work limit of `1,024 n` candidate scores
bounds the additional pass. These are performance choices. Refusing
the attempt for any reason retains the reverse result. Space is
linear and the worst-case time remains quadratic.
