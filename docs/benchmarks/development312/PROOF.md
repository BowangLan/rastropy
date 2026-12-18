# Which results are equivalent?

[Astropy source](https://github.com/astropy/astropy/blob/v7.2.4/astropy/modeling/functional_models.py) ·
[Scope and supported inputs](../../gaussians.md#spectral-lines) ·
[Python guards](../../../src/rastropy/_gaussian_line.py) ·
[Rust kernels](../../../rust/src/gaussian_line.rs)

## Contract and state

Only the owner of an active Gaussian scope on the main thread can use the
two new routes. A copied context on that thread inherits the opt-in.
The scope checks installed static methods against source and checks live
bindings, versions and normal NumPy error settings. The Rust entry point
checks the floating-point controls, alignment and sample limits. A disabled
backend, unsupported parameters, metadata-bearing dtype, subclass other
than an exact NumPy memory map, unsupported call convention, invalid
coordinate or nonpositive width goes to Astropy. Public model argument
handling, unit conversions, constraints and the fitting algorithm stay
with Astropy. Code that saved a static method before entry bypasses the hook.

A valid result owns new writable float64 storage. A derivative call returns
a list of three independent arrays in amplitude, mean, width order. No
coordinate, parameter, model, mapping or fit result is cached. An invalid
interior coordinate causes private scratch data to be discarded before
fallback. The scope restores the bindings it owns on return or exception.
If another owner replaced a binding, it leaves the replacement in place
and records a failed restoration.

## Conditional argument for the omitted tails

Let `d` be the computed binary64 difference between one coordinate and
the center, and `s` the positive width. A block of at most 256 samples can
be omitted only if every point has `abs(d) >= fl(40*s)`. The code evaluates
one continuous span from the first qualifying block through the last.
This includes any intervening gaps. It assumes no ordering of the coordinates.
If both endpoints are near the peak, the span must be the entire vector.
The revised build can validate each point while filling the exponents in
this case. It still checks **all** interior coordinates.

On the retained span, preserve the two different Astropy expression trees.

* The profile uses `(-0.5 * (d*d)) / (s**2)`.
* The amplitude derivative uses `(-0.5 / (s**2)) * (d*d)`.
* For amplitude `A` and amplitude derivative `p`, the remaining two
  derivatives use `((A*p)*d) / (s**2)` and `((A*p)*(d*d)) / (s**3)`.

Use the original parameter types for the width powers and NumPy for
the exponential. Assume strict IEEE binary64 arithmetic with round to
nearest, gradual underflow, masked exceptions and no reassociation or
multiply-add contraction. For an omitted point the squared distance
and the width square are normal, and no intermediate in the exponent
can overflow in the admitted range. Assume each relevant rounding
factor or reciprocal error factor is at least `1 − 2⁻⁴⁰`. This bound
includes the width power, the two radius factors, squaring and the
coefficient and final operations. It gives an exponent magnitude at
least `800 (1 − 2⁻⁴⁰)⁶ > 799`, for either tree. Because `ln(2) < 0.7`,
`exp(−799) < 2⁻¹⁰⁷⁵`, below half the smallest positive subnormal.
Assume the installed exponential produces positive zero there.
Consequently amplitude multiplication only supplies the sign of the
zero profile. The mean derivative also takes the sign of `d`. The
width derivative has the sign of the amplitude. Negative zero amplitudes
are included. No nonzero contribution is intentionally truncated.

[Six solver checks](prove.py) establish integer enclosure, the endpoint
case, size bounds and rational inequalities used above. They do not
prove the compiler, Python exponentiation, NumPy's implementation of
exp, vectorization on different slice alignments, or the solver trajectory.
Equivalence also assumes stable installed code and array buffers, no
concurrent writes, valid memory maps, ordinary ufunc dispatch and enough
memory. Allocation errors, low-level floating-point flags, reflection,
profilers and arbitrary edits to external libraries are outside this
argument.

## Empirical evidence

* [Differential tests](../../../tests/test_gaussian_line.py) check bytes,
  type, strides, flags, aliasing, signed zero, underflow boundaries,
  unordered coordinates, read-only and copy-on-write files, numerical
  error modes, delegation, warnings, exceptions, scope restoration and
  independent contexts. Weighted and partially fixed fits exercise
  both TRFLSQFitter and LevMarLSQFitter. Compare the full fitter diagnostics,
  input parameters, returned model parameters and residuals.
* The [large-limit record](limits.json) covers 256 seeded calls plus
  both methods just below, at and above 16,777,216 samples. The last
  size used Astropy. The checks compare every output byte by SHA-256
  plus array layout and type. Both measured builds reproduced this record.
* The [installed-suite observation](upstream.json) covers two Astropy
  modeling and two Specutils fitting modules offline. Each process had
  258 passes and the same three expected failures. Pytest reports the
  latter as skipped with the expected-failure marker, which participates
  in the ordered outcome hash. Both measured builds recorded 192 native
  line evaluations and 164 native derivative calls. The scope also
  handled 403 two-dimensional grids. The 12,219 delegated calls include
  both model classes.
* [The observer](work.py) compares the complete fit result in each
  measured worker with its own job's unscoped reference. Every window
  is retained, including fits that reach the iteration limit. The
  [report](REPORT.md) and [initial report](initial/REPORT.md) keep
  host-specific outcomes separate. Output hashing assumes collision
  resistance. Repeated calls in a prepared batch check the last result.

These are finite checks. They cannot establish identical rounding on every
CPU, equality of hidden state, or numerical equivalence for all admissible
spectra. Convergence on a window also does not establish that a single
Gaussian represents its physical absorption features.
