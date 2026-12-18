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
  4,668 calls to the nonlinear wrapper delegated on that host.
  Solver iteration counts can vary between hosts. The replay counts
  entries into Astropy's original `_wrap_deriv` with Python 3.12's
  `sys.monitoring` in both processes. Every delegated call must reach
  that function, and the number of entries plus the native Jacobian
  count must equal the local stock count. The only eligible nonlinear
  case in these test files is a weighted `Polynomial1D` of degree two
  on 10,000 points. The monitor identifies those requests in stock
  Astropy from the arguments, requires a positive count, and checks
  that Rust handles that many Jacobians with no matching fallback.
  The archive fixes the other native counts, restoration, test
  outcomes, warnings, source hashes and versions.

  For example, setting `OPENBLAS_CORETYPE=Nehalem` in both processes
  gave 4,673 derivative calls, including 25 eligible quadratics.
  With `OPENBLAS_CORETYPE=Haswell` the same host requested 4,694
  derivatives including 26 eligible quadratics. Both runs passed the
  same 310 tests. These checks cover aggregate calls across four test
  modules. They cannot establish equality of every fitted parameter.
* The [isolated workers](run.py) and [shared process](shared.py) check
  the final product of every batch, observations and input state on
  each job's own host. See the [protocol](METHOD.md) and
  [follow-up](SHARED.md). The archives retain digests and summaries,
  not every intermediate array. Their verifiers check consistency and
  reject corrupted records. Cross-host byte identity, unobserved state
  changes and general numerical equivalence of solvers remain unproved.

## Stock solver variation

The two solar campaigns agree across hosts on inputs and on the
actual basis array bytes for each size. For 262,144 samples, the two
unmodified Astropy fits produce different coefficient and singular
value hashes. The fitted values and residual hashes change as well.
The other two sample sizes agree on the recorded products.

The [diagnostic](diagnostic.py) repeats the large fit in four new
interpreters per job, with no Rastropy import. It initializes the
OpenBLAS libraries shipped with NumPy and SciPy separately. The
[first bit](../development281/blas_probe.py) requests the Haswell path
for NumPy and the second does the same for SciPy. A zero bit leaves
selection automatic. Read back both loaded core names and library
digests, then verify them after solving. A machine already using
Haswell cannot distinguish the two choices for that library.

On the [AMD EPYC 9V74](libraries/one.json), [AMD EPYC 9V45](libraries/two.json) and
[Intel Xeon Platinum 8573C](libraries/three.json) runners, automatic
selection loaded SkylakeX. Holding the machine, installation, inputs
and CPU features fixed, selecting Haswell for NumPy changed the stock
result from the [first record](large.json) to the
[shared-process record](shared/large.json). Selecting Haswell only
for SciPy left the result unchanged. See
[all three jobs](https://github.com/BowangLan/rastropy/actions/runs/50224165294).

The maximum absolute coefficient change was 3.1594 × 10⁻¹⁶.
Evaluating both sets of coefficients on the original grid changed
228,903 of 262,144 fitted samples by at most 4.4409 × 10⁻¹⁶ in normalized
flux. The [replay](libraries.py) checks both sets of parameters against
the archived hashes. With the atlas supplied it reconstructs both
fitted spectra and residuals and requires identical Astropy and Rust
predictions for each set of coefficients.

This is a sufficient way to produce both observed results. The original
timing jobs did not record loaded OpenBLAS core names. A different
library path in those jobs remains an inference. Every measured visit
still had to match its own stock reference exactly.
