# Two-distance KDE parity

The observable contract is the installed lenstronomy method called on
a fitted object. The scope preserves the public method name and uses
SciPy for fitting and triangular solves. The Rust reduction is specific
to two distances, one query and one weight per sample. Astropy remains
the reference for model construction and the distance calculations in
the [complete workloads](METHOD.md).

## Supported calls

* Use the original [1.14.0 method](https://github.com/lenstronomy/lenstronomy/blob/v1.14.0/lenstronomy/Cosmo/kde_likelihood.py)
  or [1.14.1 method](https://github.com/lenstronomy/lenstronomy/blob/v1.14.1/lenstronomy/Cosmo/kde_likelihood.py).
  The spelling changes from `logLikelihood` to `log_likelihood`. No alias
  is added. Enter the scope on the main thread and fetch the method
  inside it. Existing references keep their behavior.
* Tests cover CPython 3.12, Linux x86-64, Astropy 7.2.4 and the NumPy /
  SciPy pairs 2.4.6 / 1.17.1 and 2.5.5 / 1.18.1. The
  [wrapper](../../../src/rastropy/_lensing_kde.py) checks the numerical
  versions and hashes of the lenstronomy method module, SciPy KDE
  module and SciPy statistics binary. The measured revision uses only
  1.14.0 with the older numerical pair.
* Pass two positional Python floats or NumPy float64 values, finite
  with magnitude at most 10¹². Use exact classes, the `scipy_gaussian`
  branch and ordinary aligned, writable native float64 ndarrays.
  For 128 ≤ n ≤ 2²² samples, the data are C-order (2, n), weights
  contiguous (n,), covariance C-order (2, 2) and the Cholesky factor
  (2, 2) in Fortran order on 1.17.1 or C order on 1.18.1. This last
  restriction keeps the LAPACK solve path fixed within a profile.
* Bound sample magnitudes and the lower off-diagonal by 10¹². The
  upper off-diagonal must be zero and diagonals in [10⁻¹², 10¹²].
  Require transformed magnitudes ≤ 10⁶⁰ and each current weight in
  [0, 1]. A nonpositive, subnormal or nonfinite density delegates,
  preserving the original `log(0)` warning and its source.
* Keep the default NumPy error controls, gradual underflow, nearest
  rounding and masked hardware traps. The guard also checks selected
  function identities. Use normal imports, unmodified runtime code,
  a fixed BLAS implementation and thread configuration, sufficient
  memory and valid arrays. No concurrent writes, asynchronous reentry
  or state changes during a call. Fallback for unsupported calls
  keeps validation, warnings and argument errors in the installed method.

## State transitions

An empty private cache belongs to the outer scope. A PDF identity
selects a slot but cannot authorize reuse alone. Compare all factor
bytes and every sample byte in the current layout to private immutable
bytes. A length difference also misses. Thus neither address reuse nor
a change through an alias can substitute a different key. On a miss,
validate both arrays and solve the triangular system again. Insert a
new entry only after a successful calculation. Drop the previous slot
for that PDF and evict in insertion order until at most four entries
and 2²² total rows remain. Hits do not reorder entries. Every call
reads the live weights and solves for a new query. No result arrays
are cached. Inputs are borrowed for the native call with the GIL held.

Nested entry in the same context keeps the outer scope. A foreign
thread or independent context calls the original method. Exit clears
the cache and restores the method even on exception, unless someone
else has replaced it. The temporary class binding is observable.
The comparison excludes callable identity inside the scope, tracing,
stack frames, allocation counts, sticky CPU status flags and scheduling.

## Conditional argument

The reference reductions are in
[SciPy 1.17.1](https://github.com/scipy/scipy/blob/v1.17.1/scipy/stats/_stats.pyx#L714-L796)
and [SciPy 1.18.1](https://github.com/scipy/scipy/blob/v1.18.1/scipy/stats/_stats.pyx#L714-L796).
With factor L, solve LX = samples and Lq = query using SciPy and
the same right-hand-side shapes. Assume identical binary64 solutions
for identical inputs and fixed runtime settings. The cache invariant
above then gives the same X for a hit. For diagonal entries a and b,
the [native implementation](../../../rust/src/lensing_kde.rs) computes

```text
norm = ((1 / (2π)) / a) / b
total = +0
for each column i in order
    dx = X[0,i] - q[0]
    dy = X[1,i] - q[1]
    r2 = dx * dx + dy * dy
    total = total + weight[i] * (exp(-r2 / 2) * norm)
```

Assume binary64 round-to-nearest at each step, no contraction or
reassociation, the same exponential and equality of SciPy's power
with exponent −1 to the rounded reciprocal of 2π. The first square
is finite and nonnegative, including +0. Adding the reference's
initial +0 therefore preserves it. Given equal partial sums, the same
operations on the next row yield equal next sums. Induction from +0
gives the same density. NumPy applies its logarithm to a fresh
one-element array. The compiler, libm, BLAS, array construction and
NumPy logarithm remain empirical obligations.

[prove.py](prove.py) checks 32 local implications with Z3. They cover
byte spans, indexing, complete pairs, key lengths, deterministic
solve reuse, bounded insertion, eviction progress, the initial square
and the ordered induction step. Every premise must have a witness and
the negated conclusion must be unsatisfiable. The retained payload
bound is 128 MiB plus 128 bytes for four factor keys. Python overhead,
temporary arrays and transient copies during replacement are extra.
The model treats identical solves and exponentials as shared
functions. It does not verify the compiled extension, all possible
inputs or the dependency implementations.

## Empirical checks

* [Differential tests](../../../tests/test_lensing_kde.py) compare
  return type, dtype, shape, strides, flags, ownership, bytes, array
  independence, input state, exception arguments and warning categories
  and text. They exercise state edits, method restoration, nested and
  foreign contexts, cache eviction, read-only inputs, alternate layouts,
  missing arguments and the absent name in each release. Dispatch
  assertions distinguish native executions from reference calls.
  In each profile, 576 comparisons also check the raw density bytes
  before log rounding. They use nonuniform weights with zeros, nearly
  anticorrelated coordinates, unequal scales and queries one binary64
  step from sample coordinates. An edited state exercises the transition
  from a normal result to a subnormal, zero and back to normal.
* [limits.py](limits.py) compares against the original bound implementation
  at 127, 128, 4,194,304 and 4,194,305 rows. It also changes the last
  sample through a transposed view and forces eviction at capacity.
  The [record](limits.json) includes the resulting path counts.
* [upstream.py](upstream.py) loads two installed test files by digest.
  It invokes each supplied setup and test directly in separate stock
  and scoped processes. Both fixtures seed NumPy with 41. The
  [outcomes](upstream.json) match in warnings, RNG state and exceptions.
  The lenstronomy test passes. The optional hierArc interpolation test
  raises the same `NotImplementedError` after 10,000 evaluations because
  SciPy removed `interp2d`. That case demonstrates failure parity only.
  The complete notebook uses direct likelihoods.
* [science.py](science.py) independently parses the public chains,
  integrates the flat distance relation by quadrature and uses an
  explicit inverse covariance quadratic form in extended precision.
  The bandwidth covariance is the unbiased sample covariance times
  n^(−1/3). This [diagnostic](science.json) shares the data, model and
  statistical assumptions. Its 10⁻⁹ absolute check for distances in Mpc
  and log densities was selected after inspection. It cannot relax the
  exact comparisons in the timing protocol.

Run from a source checkout with the release extension built. Use the
locked consumer for the original interface.

```sh
study=docs/benchmarks/development289
profile=docs/benchmarks/development275/consumer
uv sync --locked --project "$profile" --python 3.12
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export PYTHONPATH="$PWD/src:$PWD" MPLBACKEND=Agg
uv run --locked --no-sync --project "$profile" python -m pytest -q tests/test_lensing_kde.py
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
for probe in limits upstream; do
  uv run --locked --no-sync --project "$profile" python -B "$study/$probe.py" | cmp - "$study/$probe.json"
done
```
