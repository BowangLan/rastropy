# What is established for polynomial models?

The reference is Astropy 7.2.4 with NumPy 2.5.5 on the same machine.
The new paths implement a single polynomial series and its direct basis
matrix. The [nonlinear Jacobian](../../polynomial-fits.md) uses its
existing separate algorithm. The [models and fitting code](https://github.com/astropy/astropy/blob/v7.2.4/astropy/modeling/polynomial.py)
defines the arithmetic order. Agreement with that order can differ
from a final rounding of the exact mathematical answer.

## Scope and eligibility

Use `rastropy.accelerate_polynomial_fits(models=True)` once on the main
thread. The [Python scope](../../../src/rastropy/_polynomial.py) requires
the installed derivative wrapper and checks original code objects
against installed sources. For each supported family it changes
`horner` or `clenshaw` and `fit_deriv` on the existing Astropy class.
It leaves the constructor, public model call, domain mapping and solver
in place. The default scope still selects only nonlinear Jacobians.
A previously saved function can bypass a later replacement.

* Power, Chebyshev, Legendre and physicists' Hermite series of degree
  1–16 qualify. The inner x argument is an aligned, C-contiguous,
  one-dimensional native float64 ndarray without dtype metadata.
  Values are finite and have magnitude at most 10⁶. Either sign of
  zero, subnormals and read-only storage are accepted.
* Direct evaluation takes two positional arguments, x and a tuple of
  2–17 coefficients. All must be Python floats, all NumPy float64
  scalars or all native float64 one-element arrays of shape `(1,)`
  satisfying the same layout requirements. Coefficient magnitudes
  are at most 10¹⁰⁰. The series length determines the degree here.
  The array length is between 256 and 33,554,432 inclusive.
* Direct `fit_deriv` accepts a positional x and an exact supported
  class. Like Astropy, it ignores extra positional parameters. The
  model's stored degree determines the number of columns. It requires
  at least 256 coordinates and at most 33,554,432 total entries.
* Supported floating-point controls on Linux x86-64, default NumPy
  error settings, no error callback, no Python trace or profile hooks
  and active scope ownership are required. Calls declined by a new
  path use the captured Astropy implementation. Eligibility applies
  to the arrays reaching that callback after any Astropy conversion.
  A retained callback or copied context after exit delegates. Nested
  scope entry is rejected. If a descriptor changes during the scope,
  cleanup leaves that foreign replacement alone, restores every other
  owned descriptor and signals failure unless an exception is active.

## Conditional equivalence argument

For power polynomials start with the highest coefficient and walk
downwards. Each update first multiplies the accumulator by x, then adds
the next coefficient on the left. For the three other bases the two
accumulators start at the last two coefficients. For degree d and loop
index i in Astropy, Rust's descending j is d + 3 − i. The coefficient
at Python index −i is therefore at j − 2. Both updates read the old
accumulators. Each input lane is independent.

The [Rust loops](../../../rust/src/polynomial.rs) keep operations
separate, including both Legendre divisions. The cubic Chebyshev path
expands the same two updates. For finite x, multiplying by two on the
left or right gives the same binary64 value, including the sign of zero.
The [symbolic checks](prove.py) use this shared doubling operation.
The functions for rounded addition, multiplication, subtraction and
division are otherwise uninterpreted. All 64 combinations of family
and degree and the separate cubic expression have the same modeled
result for every assignment of those functions. This argument would
not justify reassociating terms or using fused multiply-add.

The basis starts with one and x, or one and twice x for Hermite.
Each later row uses the same [basis recurrence](../../polynomial-fits.md#why-the-matrix-agrees)
as the existing Jacobian. Induction on the row gives identical entries
if primitive operations agree. Write a new C-order array of shape
`(degree + 1, n)`. Its transpose has the same shape, strides and owner
relationship as Astropy's axis rotation. Astropy continues through the
original weighting, masks, constraint handling, solve and diagnostics.

Z3 checks chunk and tail coverage, basis offsets, predecessor ordering,
distinct cells and a finite-word implication. An integer calculation
bounds intermediate magnitudes. The initial bound 2³³³ covers the
coefficients, and |x| ≤ 2²⁰. Bounding a rounded result by twice the
exact magnitude plus one gives growth below 2³² per step, including
the largest degree-dependent factor and final product. After 16 steps
this remains below 2⁸⁴⁵. The bound rules out overflow in these modeled
recurrences. It says nothing about the conditioning of a fitted model.

These results require ordinary binary64 primitive operations with
nearest rounding and gradual underflow, no contraction or reassociation,
stable class bindings and installation, valid array storage and no
concurrent mutation or reentrant hooks. They do not verify compiled
machine code, numerical libraries, memory exhaustion, floating-point
status flags, wrapper identity or traceback locations.

## Empirical checks and remaining gaps

* [Differential tests](../../../tests/test_polynomial_models.py)
  compare bytes, layout, the backing array, ownership, warnings, exception
  type and message, masks, weights, fixed coefficients, in-place fits,
  rank deficiency, descriptor restoration and copied contexts. All
  degrees cover all eight possible remainders of the native loop.
  [Native buffer tests](../../../tests/test_native_buffers.py) include
  unaligned inputs. These are finite observations.
* The [independent oracle](audit.py) uses rational ascending basis
  functions at −1, 0 and 1 with alternating integer coefficients. It
  checks 179,424 outputs including repeated entries. Of 48 distinct
  degree and coordinate pairs for Legendre evaluation, 26 differ
  from the exact polynomial rounded only at the end. The largest
  absolute difference is 2.84 × 10⁻¹³. Rounding the rational recurrence
  at each step recovers the observed values. Rust and stock agreed in
  bytes, including zero signs. Fractions alone cannot verify zero signs.
  The [boundary run](limits.json) compares the last eligible size,
  its predecessor and its successor for a cubic, using blocks of
  stock results and requiring the expected dispatch totals.
* [Four installed test modules](upstream.py) passed in separate stock
  and accelerated processes with matching outcomes and warning records.
  The [saved counters](upstream.json) give 310 passes and three expected
  failures recorded as skipped by pytest. Only 29 series calls, three
  direct basis calls and 26 nonlinear Jacobians used Rust. Another
  4,668 calls to the nonlinear wrapper delegated. No claim extends
  the native coverage of this sample to every upstream test.
* The [isolated workers](run.py) and [shared process](shared.py) check
  the final product of every batch, observations and input state on
  each job's own host. See the [protocol](METHOD.md) and
  [follow-up](SHARED.md). The archives retain digests and summaries,
  not every intermediate array. Their verifiers check consistency and
  reject corrupted records. Cross-host byte identity, unobserved state
  changes and general numerical equivalence of solvers remain unproved.
