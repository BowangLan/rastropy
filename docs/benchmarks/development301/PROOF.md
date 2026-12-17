# What the integrated Gaussian path preserves

The [Python scope](../../../src/rastropy/_quadrature.py) selects the model and
calls it in batches. [Rust](../../../rust/src/quadrature.rs) places quadrature
nodes, reduces their values and checks the first panel. It shares the positive
panel rule with the [cosmology code](../../../rust/src/flat_distance.rs).
The reference paths are [Astropy discretization](https://github.com/astropy/astropy/blob/v7.2.4/astropy/convolution/utils.py),
[Gaussian evaluation](https://github.com/astropy/astropy/blob/v7.2.4/astropy/modeling/functional_models.py),
[Python integration](https://github.com/scipy/scipy/blob/v1.18.1/scipy/integrate/_quadpack_py.py)
and [SciPy QAGSE and QK21](https://github.com/scipy/scipy/blob/v1.18.1/scipy/integrate/__quadpack.c).
The [existing attribution](../../../src/rastropy/THIRD_PARTY_NOTICES.txt)
covers the rule derived from SciPy.

## Admitted calls

* Use the original `discretize_model` with `mode="integrate"`, including
  calls from Gaussian kernels and Photutils. Use the checked CPython 3.12
  Linux x86-64 wheels, Astropy 7.2.4, NumPy 2.5.5 and SciPy 1.18.1.
  The scope checks the hashes of the SciPy Python integrator and the
  compiled extension, selected functions against source and several live
  bindings. Require nearest-even rounding, gradual underflow, masked
  hardware exceptions and NumPy defaults.
* Use an ordinary, single, unitless `Gaussian1D` or `Gaussian2D` with
  scalar binary64 parameters, no custom getters, setters or ties,
  ordinary method bindings, amplitude in [10⁻²⁰, 10²⁰], widths in
  [0.01, 10⁴], means within ±10⁷ and rotation within ±100 radians.
  Quantities, custom models, negative amplitudes and model sets delegate.
* The ranges are pairs in tuples. The start and stop are integers or half
  integers within ±10⁷ and differ by a positive whole number. Admit
  1 through 65,536 bins or pixels in total. A binary64 vector of centers
  is contiguous and aligned. A sample matrix has 21 or 441 columns.
  All samples must be in [10⁻²⁴⁰, 10¹⁰⁰]. These checks reject zero
  tails and prevent the mass estimate from falling below the error
  floor activation threshold. Refuse the entire batch result if any
  panel fails, including a failure in the last chunk.
* Assume unchanged source and function semantics, ordinary installed
  libraries, no callbacks or concurrent writers, stable model state
  across the call, sufficient memory and a synchronous main-thread
  scope. Metadata reflection, profiling callbacks, other threads
  observing module bindings, signal handlers, pending FP status bits
  and resource exhaustion are outside the equivalence claim.

## Machine-checked statements

[prove.py](prove.py) checks satisfiability of each domain and requires
its conjunction with the negated claim to be unsatisfiable. It also
checks rational bounds on binary64 addition growth. These are proofs
about the stated models. They do not verify generated machine code.

1. With chunk size 4,096 in one dimension or 256 in two dimensions,
   quotient and remainder assign each output index to one chunk up to
   the final clipped boundary. For a pixel at index `i` the nested
   sample with outer index `a` and inner index `b` is at
   `441*i + 21*a + b`. The inverse recovers all three indices. Even
   the maximum native input occupies less than 2³¹ bytes.
2. The two slots `1+2*j` and `2+2*j` cover all 20 noncentral values
   uniquely. Slot zero is the midpoint. Doubling physical coordinates
   turns all edges into exactly representable integers. For unit bins
   the reference midpoint is the center and the half-width is 0.5.
   The Rust code computes center minus and plus the same scaled node.
3. All Kronrod weights lie in [2⁻⁷, 1]. With nonnegative samples the
   sum of absolute weighted values is the weighted sum. Counting just
   the midpoint contribution bounds the positive integral from below
   by 2⁻⁸ times the smallest sample. There are only 21 positive terms.
   Their addition and multiplication growth fits within a factor of 64,
   using the rational inequality in the script. Two applications stay
   inside the normal range and keep the 50-epsilon error floor active.
4. Write `e` for the computed error, `s` for the weighted absolute
   deviation and `t` for `1.49e-8 * max(1, area)`. If `2*e < t` and
   `2*e < s` and SciPy's actual error is nonnegative and at most
   `2*e`, its error is below tolerance and unequal to `s`. QAGSE
   therefore returns after its first panel with its default subdivision
   limit. Its roundoff rejection requires exceeding tolerance. This
   proof is conditional on the stated relationship between the errors.
   The additional half-bound lemma works on unsigned bit patterns of
   nonnegative finite binary64 numbers, merging the two zeros. It
   assumes the standard exponent encoding and nearest-even division
   by two. For exponent fields 0 and 1 the step is 2⁻¹⁰⁷⁴. An odd
   significand divided by two rounds up exactly when its two low bits
   are 11. Higher exponents drop by one. Under this model, testing
   `e < rounded(b/2)` implies that doubling `e` stays finite and strictly
   below `b` even at the normal to subnormal transition. Apply this
   separately to `b = s` and `b = t`.

## Link to actual arithmetic

SciPy's initial 21-point rule uses one center, the five embedded
Gauss pairs and then five extra Kronrod pairs. The shared Rust panel
uses the same binary64 constants and summation order, including the
order of the spread calculation. It performs separate additions and
multiplications. For each pixel it applies the rule along y for every
x and then along x. The inner errors affect acceptance only. On the
first-panel branch neither the error estimator nor any adaptive
extrapolation changes the returned weighted sum.

For a bitwise match, scalar and batched Astropy evaluation must return
the same binary64 element at every corresponding node. This includes
NumPy's exponential and trigonometry, parameter broadcasting and the
absence of fused arithmetic. The spread, area and tolerance must agree
between builds. The error-estimator power function must meet the
bound above. These compiler, NumPy and libm obligations are empirical
on the tested systems. They are not consequences of the integer proofs.
Use of the original model preserves its expression tree. It does not
prove that all vectorized transcendental implementations round identically.

If every requirement holds, accepted inner integrals equal the original
values bit for bit, and therefore the outer sums do too. The returned
array is newly allocated, owns its memory and has the original shape
and order. The original Gaussian kernels still normalize their own
arrays. Photutils still clips, adds and measures the sources in catalog
order. The scope stores no parameter, integral or output cache.

## Evidence and gaps

The [public tests](../../../tests/test_gaussian_integration.py)
compare state, memory layout, warnings, exceptions and numerical bytes.
They check direct SciPy node locations, negative and zero amplitudes,
narrow and displaced models, inner and outer rejections, malformed
buffers, replacement of hooks, parameter updates, independent output
storage, exception cleanup, nesting and calls from another thread.
For 126 one-dimensional profiles the tests inspect SciPy's panel and
evaluation counts. Any case actually subdivided by SciPy must decline
in Rust. Three further cases check subdivision in x only, y only
and neither axis using the two nested calls.
The [import tests](../../../tests/test_discretize.py) exercise the local
package and the deep import. The [larger probe](check_models.py) compares
512 one-dimensional and 64 two-dimensional cases with their actual
scalar callbacks. It also tests the maximum output at selected indices
and rejection late in a second chunk. The optional Photutils probe
checks background addition, clipping, overlap and a fully excluded star.

The [node probe](check_nodes.py) compares 79,716 binary64 values before
any weighted sums. It covers both amplitude endpoints, widths reaching
0.01 and 10,000, rotations of ±100 radians, centers near both coordinate
limits and selected cells from batches up to each chunk limit.
The [CPU comparison](CPU.md) separates same-setting agreement from
changes in stock results when the NumPy execution target changes.
The numerical bounds in that report are observed differences only.

[Upstream comparisons](upstream.py) cover the installed discretization,
kernel class and kernel convolution test files. Each local arm had 335
passes and three skips. Only three integrals took the accelerated route
there. Two more delegated. Passing a delegated test proves nothing
about Rust's arithmetic. In particular, behavior outside the guarded
domain depends on Astropy and SciPy. The [real measurements](REPORT.md)
show variation in the numerical hashes of stock calculations between
hosts. A general proof for all builds, full private state equivalence,
warning call stacks and arbitrary user modification of internals remain open.
