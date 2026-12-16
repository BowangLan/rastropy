# What the CCD checks establish

[Arithmetic implementation](../../../rust/src/uncertainty.rs) · [Eligibility](../../../src/rastropy/_uncertainty.py) · [Median implementation](../../../rust/src/spatial_median.rs) · [Z3 checks](prove.py)

## Reference and contract

The reference is the installed Astropy 7.2.4 implementation of
[StdDevUncertainty and the variance propagation mixin](https://github.com/astropy/astropy/blob/v7.2.4/astropy/nddata/nduncertainty.py#L651-L985).
This is the first-order independent-error branch documented by
[Astropy](https://docs.astropy.org/en/stable/api/astropy.nddata.StdDevUncertainty.html).
It says nothing about whether two measured errors really are independent.

The scope replaces four private propagation methods for the duration of a
synchronous main-thread block. Astropy still performs the public operation,
dispatches on the uncertainty classes, constructs the output and applies
the mask, units and metadata. The source digest and method identities are
checked. Ordinary exact CCDData and NDDataRef parents must refer back to
the supplied exact StdDevUncertainty. Dense, aligned, C-order native
binary64 arrays must match the result shape, with one to three dimensions
and 4,096 to 16,777,216 elements. An operand without errors may instead
hold an ordinary float64 scalar. Both errors cannot be absent on this path.
Zero correlation is an exact Python float or integer. Per-array correlation
always goes back to Astropy, including an all-zero array.

Each present error must use the same unit object as its parent. Only unitless
data, an explicit list of ordinary astronomy units, and scale-one single-base
products with power one are admitted. For sums and differences the result unit
must also be identical. This excludes the branch that needs a scale change.
A normalized composite electron after applying gain is an example.
An unrecognized representation, version, non-default NumPy error policy or
ineligible buffer delegates the whole method. Scalar powers and the fourth
power use NumPy on the original representation, only after a range check.
The native routines retain the GIL, borrow read-only slices after checking
length, layout and alignment, and return newly allocated arrays of the final
shape. No input data or uncertainty result is cached.

## Conditional arithmetic argument

Let `a,b` be the parent values and `s,t` the two error planes. A term for
a missing error is +0. Let `sq(x)` mean a separately rounded square and
`RN` round to nearest, ties to even. The operations are performed in this
order, with the same operand precision as the reference.

| Operation | Numerator | Argument of square root |
|---|---|---|
| add, subtract | `RN(sq(s) + sq(t))` | numerator |
| multiply | `RN(RN(sq(b) * sq(s)) + RN(sq(a) * sq(t)))` | numerator |
| divide | same as multiply | `RN(numerator / NumPy(b**4))` |

There is no fused multiply-add in the model. Taking the absolute value of
a nonnegative term and adding the final +0 have no effect, including at
+0. Squaring −0 produces +0. A zero denominator is excluded. Replacing
the multiplication path by `abs(b*s)` would drop intermediate roundings.
Replacing the fourth power by repeated squaring can also change the quotient.

The raw operand guard permits zero and magnitudes in [2⁻¹⁰⁰, 2¹⁰⁰).
A nonzero rounded square is in [2⁻²⁰⁰, 2²⁰⁰]. Even allowing the wider native
bounds on scalar factors and divisors, nonzero weighted terms stay in
[2⁻⁴⁰¹, 2⁴⁰¹], sums in [2⁻⁴⁰¹, 2⁴⁰²], and nonzero quotients in
[2⁻⁸⁰², 2⁸⁰³]. These closed power-of-two endpoints are representable and
rounding is monotone. There is no cancellation. Neither overflow nor gradual
underflow is needed. Given identical scalar powers, array squares, elementwise
division, addition, multiplication and square root roundings, the result bits
follow by composition. The Linux x86-64 floating-point environment guard
requires masked exceptions and round-to-nearest with gradual underflow.

## Rank filter

The [existing window argument](../development267/PROOF.md) still applies.
The new sort stores a padded position in the low ten bits of a transformed
binary64 value. Each tile contains at most 1,024 positions including the
halo. A sort of the packed words permutes all those positions, preserving
repeated contributions of the same reflected detector pixel. The high
54 bits order distinct prefixes. Two different values can share a prefix.
After sorting, a full-precision adjacent comparison checks every pair. If
there is any inversion the entire tile is sorted again using full binary64
total order. Otherwise induction on the prefix length gives sortedness.
NaNs, infinities, subnormal values and −0 are excluded. Any remaining ties
have identical bits, so tie order cannot change the selected value.

Ranks are unique even for equal values. Each strip is disjoint from the
others as a set of padded positions. XOR removes the departing strip and
adds the new strip. Selecting the zero-based rank `size² // 2` yields the
middle sample of the reflected square. Output tiles are disjoint. The
AVX2 and POPCNT specialization shares the same algorithm as the scalar path.

## Proof boundary

Run `uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python docs/benchmarks/development284/prove.py`.
The solver checks satisfiable premises and unsatisfiable counterexamples for
position decoding, multiplicity, prefix order, the adjacency induction step,
a strip update, unsigned magnitude tests, absolute value and zero addition,
and real interval implications. These are lemmas about explicit models.
The argument also assumes the standard sorting, NumPy and Rust contracts,
ordinary stable unit objects, correct CPU feature detection, and no external
mutation of shared buffers, classes, or numeric settings during an operation.
There is no formal verification of generated machine instructions, the
dependency implementations, allocation failures, Python introspection,
sticky hardware exception flags, or concurrent access to global hooks.
The wrapped methods are visible to inspection while a scope is active.

[Propagation tests](../../../tests/test_uncertainties.py) compare bytes, array
ownership, aliasing, writability, units, class, masks, metadata, warnings,
failures and input state. They exercise changed and detached parents, restored
and conflicting hooks, worker threads, disabled execution, very wide exponents,
zero divisors and unsupported representations. [Median tests](../../../tests/test_spatial_precision.py)
compare SciPy at every admitted size, including nearly indistinguishable values,
repeated reflections, extreme magnitudes and partial tiles. The upstream tests
and full workflows are empirical checks. They do not establish bitwise equality
for every legal array or for a different Astropy version or hardware profile.
