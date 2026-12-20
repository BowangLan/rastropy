# When the LambdaCDM integrals use Rust

[Usage](../../cosmology.md#curved-lambdacdm-distances) ·
[Guard](../../../src/rastropy/_curved_distances.py) ·
[Implementation](../../../rust/src/curved_distance.rs) ·
[Differential tests](../../../tests/test_curved_distances.py)

## What is compared?

Construct the original [Astropy LambdaCDM](https://docs.astropy.org/en/stable/api/astropy.cosmology.LambdaCDM.html)
class. Use the same model parameters and the same redshifts with and
without `rt.accelerate_curved_distances()`. The public methods
`comoving_distance`, `lookback_time` and `absorption_distance`
use [Astropy's original wrapper and integrand definitions](https://github.com/astropy/astropy/blob/v7.2.4/astropy/cosmology/_src/flrw/base.py)
as the reference. The first two scale their integrals by the Hubble
distance and time in Astropy. Absorption distance returns the integral
directly. Luminosity and angular diameter distances can use this work
through their ordinary composition. They contribute no additional
independent solver.

The target is exact result bytes, including the sign of zero, unit,
class, shape, dtype, strides, ownership and writeability. Preserve the
input, model's lazy cache transitions, and ordinary column names, formats,
descriptions and ownership of metadata and indices. Preserve the warning
category and message sequence and exception type and text for tested
invalid inputs. Original and accelerated calls can have different stack
traces, profiles and dispatch counters.

## Sufficient conditions

* CPython 3.12, little-endian Linux x86-64 with tested floating-point
  control, Astropy 7.2.4, NumPy 2.5.5, SciPy 1.18.1, checked module and
  extension digests. The scope tests default NumPy error policy, buffer
  size, callback identities, attributed functions, live class bindings
  and the reference `np.vectorize` configuration. It checks two scalar
  callbacks at 65 points for each of three integrals once per process
  before accepting work. A mismatch defers future work. These checks
  assume trusted, unmodified packages. They cannot detect arbitrary
  in-process tampering.
* Exact `LambdaCDM`, Astropy's original
  [Cython callbacks](https://github.com/astropy/astropy/blob/v7.2.4/astropy/cosmology/_src/flrw/scalar_inv_efuncs.pyx)
  with no radiation or with massless neutrinos. Require 0.15 ≤ Ωm ≤ 0.5,
  0.45 ≤ ΩΛ ≤ 0.85, |Ωk| ≤ 0.15, 0 ≤ Ωr ≤ 0.001 and the ordered density
  sum within 10⁻¹² of unity. Astropy supplies these coefficients. It
  retains its choice of analytic formulas and all massive-neutrino cases.
  `FlatLambdaCDM` and other subclasses keep their own paths.
* The underlying integrals run from zero. The comoving lower endpoint
  must be a Python float or int equal to zero. Other endpoints, unknown
  keyword arguments and invalid arities pass through. The outer public
  wrappers may handle a keyword and issue a warning before entering
  this layer. A method bound before entry may retain its old behavior.
* One aligned contiguous real vector of 32 to 8,000,000 float32 or
  float64 values, in either byte order, with no dtype metadata. Plain
  arrays, exact Quantities with only the redshift unit and a subset of
  [ordinary unitless Columns](../../../src/rastropy/_cosmology_scope.py)
  qualify. Indexed, masked and metadata-bearing Columns delegate.
  Each endpoint must be ±0 or in [10⁻⁹, 6]. A numerical ambiguity or
  out-of-range value at any index defers the complete call.
* Synchronous main-thread work with stable objects and sufficient memory.
  While installed, the temporary subclass bindings are visible to all
  threads. A thread or context without the active token runs the original
  code. Copied contexts can inherit the token. Nested entry does not
  install a second layer. On ordinary or exceptional exit the scope
  removes only its own bindings. It preserves foreign replacements.
  Concurrent mutation, reflection on class dictionaries, adversarial
  private state, tracing, object addresses and interrupts are outside
  this contract.

## Computation and conditional argument

Write `t = 1 + z`. In the admitted family the square of the expansion
rate relative to the present rate is
`((Ωr * t + Ωm) * t + Ωk) * (t * t) + ΩΛ`. The three dimensionless
integrands are `E⁻¹`, `E⁻¹ / t` and `t² E⁻¹`. See
[Hogg's distance measures](https://arxiv.org/abs/astro-ph/9905116).
Match the reference operation order, including the integer square
compiled as multiplication in the extension and the separate Python
power for the absorption weight. Preserve the power of −0.5. Replacing
it by an algebraically equivalent reciprocal square root need not
preserve the last bit.

1. The [panel rule](../../../rust/src/quadrature.rs) follows
   [SciPy's QAGSE](https://github.com/scipy/scipy/blob/v1.18.1/scipy/integrate/__quadpack.c#L1370-L1464).
   It evaluates a 21-point Gauss–Kronrod rule, with the embedded Gauss
   nodes first and the same summation order. The inputs are nonnegative.
   Thus the weighted absolute values coincide with the ordinary sum.
   A zero endpoint returns positive zero with no calls.
2. For positive endpoints set the stopping tolerance to
   `1.49e-8 * max(1, area)`. Accept a zero error or an error below
   `0.999999` times this tolerance and unequal to the estimated deviation.
   Only split if error exceeds `1.000001` times the tolerance and differs
   from the deviation. Others delegate. After one split use the same
   ordered update `(error + (e0 + e1)) - error`. Require a result below
   `1e-8` before returning the sum. Longer adaptive paths use SciPy.
3. This decision argument assumes identical rounded nodes, integrands,
   sums and error estimates, ordinary QAGSE control state and the pinned
   tolerance and iteration defaults. Here the roundoff flag at the first
   panel would require an error exceeding the tolerance yet bounded by
   100 machine epsilons times the positive area. The default tolerance is
   larger than this bound. A single bisection cannot reach 50 intervals
   or the successive roundoff counters. The positive lower cutoff keeps
   the first two panels far from underflow. Equality of compiled
   floating-point operations is an empirical obligation.
4. The kernel owns a copy while the GIL is released. For at least
   2,048 endpoints, it uses up to 65,536 temporary slots for one integral
   of one model. A slot stores the full binary64 key and result. Zero
   bypasses lookup. Four candidates are inspected, comparing every key
   bit. On collision or eviction compute the integral again. Initially
   all keys are zero. Each store preserves the relation between keys and
   exact outputs, so induction over the input order establishes reuse for
   a deterministic integrand. There is no rounding into bins, sorting,
   model-global cache or cross-call reuse.
5. Python restores a writable, owning copy or constructs a matching
   `Column` via `empty_like`. Astropy handles the rest of the model
   calculation. Failure of a numeric guard publishes no partial output.
   The original function sees the complete original arguments.

## What is proved and what is measured?

[prove.py](prove.py) checks **13 conditional claims** with Z3. It
requires a satisfiable premise and an unsatisfiable counterexample.
The real-number claims cover polynomial equivalence, bounds on the
denominator and integrands and the inner nodes. Other claims cover the
stopping inequalities given equal estimates, key reuse, preservation of
the slot invariant, probe bounds, vector addressing and private writes.
This is a model of these obligations. It does not verify the compiler,
libm, NumPy, Python ownership machinery or the full adaptive algorithm.

[screen.py](screen.py) calls SciPy directly with full diagnostics for
16 models and three integrals. It tests regular, geometric, random,
float32-origin and boundary values. It locates transitions on a finite
redshift grid and bisects down to adjacent binary64 inputs, then tests
both sides and offsets. A rejected vector is recursively divided **for
diagnosis only**, to classify individual endpoints. Production always
delegates the entire vector.

| Observed scalar outcomes on the local qualified build | Count |
|---|---:|
| Exact positive zero at either signed endpoint | 96 |
| Exact bytes, 21 SciPy evaluations | 502,863 |
| Exact bytes, 63 SciPy evaluations | 87,425 |
| Declined by Rust | 336 |
| Total | 590,720 |

The 560 extra samples around transitions are included in this total.
All 42 mixed vectors with declines ran in Astropy and matched the
scalar results. The SHA-256 of the ordered input and reference arrays
was `80a7657680ad3316724026b8be87bf234df8aba5023a0f126a05abdaf6b576e6`.
These are empirical counts on one build. The grid can miss a narrow
transition. The sample fraction is unrelated to a user hit rate.

[Public tests](../../../tests/test_curved_distances.py) cover the model
and result state, scalar and multidimensional delegation, argument errors,
ordinary and nonstandard Columns, owned results, changed inputs and
bindings, warning policy, thread and context isolation, CLI and exception
restoration. [Rust tests](../../../rust/src/curved_distance.rs) include
a forced eight-key collision at the last slot. The
[buffer tests](../../../tests/test_native_buffers.py) exercise malformed
alignment at the private boundary.

[upstream.py](upstream.py) compares 12 installed Astropy suites with
internet access disabled in four fresh interpreters, with and without a
prior model call and with and without the scope. Each run had **1,415
passes, 50 skips and 26 expected failures**. The normalized observations
matched, including registration of the test classes. After excluding
the warm-up, all 731 cold and 739 warm observed calls delegated. This
exercises the fallback contract. The scalar screen and public tests
supply the evidence for accepted native work.

No exhaustive binary64 equivalence, uniform scientific error bound
against exact integration, third-party subclass parity or portability
to an untested stack is claimed. The pinned SciPy implementation can
share numerical error with this kernel. A different CPU or math library,
even with the same Python packages, is a remaining risk.

## Replay

Use the locked project environment with a release build of the extension.

```bash
study=docs/benchmarks/development366
export PYTHONPATH="$PWD/src:$PWD"
uv run --locked --python 3.12 python -B -m pytest -q tests/test_curved_distances.py tests/test_native_buffers.py
uv run --locked --no-sync python -B "$study/screen.py"
uv run --locked --no-sync python -B "$study/upstream.py"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
```
