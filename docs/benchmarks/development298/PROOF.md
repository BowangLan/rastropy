# What the arithmetic and replay checks cover

The [scope and input restrictions](../development297/PROOF.md) are
unchanged. The two new optimizations act on the accepted proposals
within a single emcee call. The [Python adapter](../../../src/rastropy/_lens_ensembles.py)
still owns filtering, sample validation, transformations, log scores,
draws and delegation. The sampler owns the move, acceptance decision,
chain, blobs and persistence. The public parity target is the original
sampler with Astropy 7.2.4, hierArc 1.1.2, lenstronomy 1.14.0 and the
specified dependencies, including their rounding on the comparison host.

## Distance grids

[Each grid](../../../rust/src/flat_distance.rs) stores 21 rounded powers
of `1 + z` for every interpolation interval. Nodes depend only on its
two endpoints. Assume identical binary64 operations, deterministic
`powf`, round to nearest with ties to even, gradual underflow, masked
exceptions and no intervening mutations. Recomputing one power with the
same operands gives the same word. Each model still computes its own
integrand at those powers. The ordinary and shared paths call the same
panel reduction and acceptance functions with the same ordering.

If at least two proposals have passed the bounds and **all** matter
fractions have identical binary64 words, the unscaled area and error
test for each interval are identical across these models. The scale
can still vary with H₀. Each output starts from positive zero and
advances by adding the rounded product of its own scale and that
interval's area. The [Z3 check](prove.py) shows that equal input words
and equal prefixes give the same next word under deterministic panel,
multiplication and addition functions. Induction covers all prefixes.
A multiplication of the final unscaled prefix would require a different
rounding argument. No grid data survives a call.

## Independent density queries

The [worker partition](../development297/prove.py) assigns a contiguous
slice to each active worker. Within a slice with at least three queries,
[the vector implementation](../../../rust/src/lens_ensemble/lanes.rs)
packs successive queries into groups of four or eight. Each query uses
both coordinates. Missing lanes duplicate the first live pair and the
store writes only the live results. For each possible slice length up to
1,024, Z3 proves that the block and lane for every live output exist,
are unique, and index both coordinates in bounds. Unaligned vector loads
and stores use fixed-width local arrays. The two indexed loads access
128-element arrays at indices masked to seven bits.

The scalar and vector paths use two subtractions, two squares and an
addition per sample. Validated magnitudes bound both differences by
about 2 × 10⁶⁰, keeping the sum of squares below 10¹²². Negating a
nonnegative square and dividing by two gives the same exact real as
multiplying by −0.5. The zeros have the same sign after these operations.
Assuming one correctly rounded operation in either case, this also holds
when the result underflows. The solver checks the real identity only.

Each lane visits samples in original order. The normalizer is computed
by successive divisions. The exponential is multiplied by it, then by
the weight, then added to the running sum. There is no horizontal sum or
fused multiply-add in that sequence. Z3 checks the induction step given
identical prefixes, weights, normalizers, deterministic operations and
**equal exponential words**. Starting at positive zero yields equal
densities under these conditions. A nonpositive or non-normal density
declines the entire batch before the adapter advances random state.

## The exponential assumption

The fused polynomial and reduction follow the N=128, order-five
variant of Arm Optimized Routines [exp.c](https://github.com/ARM-software/optimized-routines/blob/v24.05/math/exp.c)
and [exp_data.c](https://github.com/ARM-software/optimized-routines/blob/v24.05/math/exp_data.c).
See the [license](../../../src/rastropy/THIRD_PARTY_NOTICES.txt).
A group with any argument at or below −512 uses the system function
for every lane. For remaining arguments the reduction computes one
fused multiply-add with a binary64 approximation of 128 / ln(2) and
a bias of 1.5 × 2⁵².

* Z3 bounds the exact biased result within [2⁵², 2⁵³), away from
  both endpoints. Here binary64 spacing is one. Given rounding to a
  nearest integer, Z3 bounds the signed offset k by −94,549 and zero.
* The bit-vector model proves that the low seven bits select k modulo
  128. Adding the shifted biased word to the preadjusted scale word
  implements a change of floor(k / 128) to its exponent. The resulting
  biased exponent is between 284 and 1023, with unchanged fraction bits.
* The [table generator](table.py) computes heads and relative tails
  from 2^(i/128). Two decimal precisions, 100 and 180 digits, yield the
  same words. The checks validate all exponent ranges and compare the
  generated source with the checked-in Rust arrays. Agreement at the
  two precisions is empirical evidence.

The runtime requires Linux GNU x86-64, glibc 2.39 or 2.43, an admitted
floating-point environment and AVX2 plus FMA. The build enables the
eight-lane candidate with Rust 1.89 or later and the runtime also
checks AVX-512F. A candidate must pass a probe of 32,768 inputs against
the local scalar function. Failure tries a narrower implementation or
uses scalar code. The probe runs once per process for each candidate
tried. Each worker checks its floating-point environment. Chunks with
one or two queries always use the scalar sum. Assume the CPU features
and math library remain consistent across workers.

## Empirical evidence and open obligations

* The Rust test compares over one million arguments on the selected
  vector width when available. The [native-boundary tests](../../../tests/test_lens_lanes.py)
  bracket every half-integer threshold of the represented reduction
  factor on the vector range. Five nearby radii per threshold give
  472,740 comparisons with scalar `math.exp` after squaring. An exact
  unit normalizer and a single nonzero weight expose the exponential
  word directly. Other cases cover short groups, changed inputs, live
  weights, tiny contributions, deep tails, invalid batches and grids
  with fixed or varying matter fraction.
* The [sampler tests](../../../tests/test_lens_ensembles.py) check returned
  bytes, warnings, failures, fallback, RNG, continuation and restoration.
  The [experiment](METHOD.md) records move and numerical digests in audit
  processes only. All processes check outputs and terminal state.
  [Independent integration and summation](../development297/science.py)
  check the three public scans within an absolute log-density tolerance
  of 10⁻⁹. This tolerance never relaxes the within-job equality test.
* The proofs concern explicitly modeled identities. They do not certify
  code generation, memory safety of the compiled intrinsics, rounding
  of every system exponential or power, or all observable behavior of
  the Python stack. An untested math-library difference could change an
  acceptance decision. Cross-machine bit identity, hidden state, timing,
  profiling hooks, status flags, signals, concurrent mutation and
  resource failures are outside the guarantee.
