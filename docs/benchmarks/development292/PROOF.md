# What the sensitivity scope preserves

This is an optional optimization of a downstream consumer of Astropy.
The reference is the pinned Gammapy 2.2 [estimator](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/gammapy/estimators/parameter.py),
[model selection](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/gammapy/modeling/selection/nested.py)
and [prediction cache](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/gammapy/datasets/evaluator.py).
The scope retains the actual Astropy unit conversions and Gammapy classes.

## Assumptions and admission

Use the [locked consumer](consumer/pyproject.toml) on Linux x86-64, the
main thread, default floating-point controls and the standard, unmodified
scientific packages. The code checks dependency versions, a digest of 15
Gammapy source files, selected bindings, type identities and NumPy error
settings. These checks do not establish the integrity of the entire process.
Assume exclusive access to the datasets, static model, parameters, maps,
unit registry and response cache throughout each synchronous root search.
Tracing, user callbacks, interleaved tasks, dynamically replaced bindings,
external writes to mapped files and exceptions caused by resource
exhaustion are outside the argument. No plan is shared across searches.

The estimator must test one normalization against zero. Every observation
must be a stock SpectrumDatasetOnOff with one contributing evaluator,
a shared ScaleSpectralModel normalization, a safe mask, no fit mask, no
spatial or temporal model, no penalties or parameter prior, and WStat.
Use 1 to 1,024 observations with a common width of 1 to 1,024 bins.
The region cubes have trailing dimensions (1, 1). Predictions and nominal
background are unitless float64. The mask is boolean. Counts and acceptance
can be packed, non-native FITS columns. NumPy and Astropy read those
arrays. Rust receives newly packed aligned buffers. The first version
copied these buffers again. The revised version checks all three
addresses before borrowing any slice, keeps the GIL and returns a
separate allocation. The two output planes are disjoint. A failed
element range check discards the entire temporary result. No input
is written or retained by Rust. See the complete
[predicate](../../../src/rastropy/_gammapy_sensitivity.py) and
[native limits](../../../rust/src/asimov.rs).

## Conditional argument

1. Gammapy owns the first successful positive trial and any initial
   zero trial. This performs the normal response evaluation, unit and
   geometry checks, covariance updates and null restoration. A candidate
   plan must reproduce that positive statistic with the same scalar
   class and bytes. Failure to prepare a plan keeps the reference path.
   The check is a useful counterexample detector, not a proof for later
   normalizations.
2. Suppose the evaluator ends that trial with a zero prediction, latest
   norm zero and a positive cached template at anchor `a`. The next
   admitted norm `v` is positive and differs from `a`. Only this parameter
   changes. Gammapy then scales the template by `v / a`. A second request
   at `v` reuses the prediction. Evaluating the null yields zero without
   updating the template. Thus the starting cache values are restored
   for the next trial. At equality with the anchor, Gammapy can refresh
   the response. That trial and other rejected inputs go through Gammapy
   and invalidate the plan.
3. For each bin the kernel performs the ordered binary64 operations
   `ratio = v / a`, `signal = +0 + template * ratio` and
   `counts = signal + background`. The positive zero models stacking
   into an empty map. The background is computed with Gammapy's actual
   acceptance and off counts. Nonnegative bounds exclude overflow of
   these three operations. Under round-to-nearest, gradual underflow,
   no reassociation or fused multiply-add and identical unit conversion,
   the scalar operations have the reference order. The code invokes
   Gammapy's own WStat twice and uses NumPy's nan handling, mask indexing
   and per-observation sum in reference order. It assumes the same
   numerical implementations for equal-shaped contiguous inputs.
4. The reference restores the scalar value and factor and leaves the
   tested parameter unfrozen. The scope calls the original value setter.
   The one-dimensional error must be a fixed point of the variance to
   standard-deviation round trip. The argument requires ordinary,
   synchronized, unaliased covariance storage. Gammapy's parameter
   restoration context, significance conversion and root solver run
   normally. Induction over their deterministic trial sequence then
   gives the same selected result, conditional on these invariants.

## Machine-checked claims

[prove.py](prove.py) asks Z3 for a witness to each domain, then checks
unsatisfiability of the negated claim. It covers flattened addresses,
non-overlap and row order, the one-parameter cache transition model,
loose real arithmetic bounds assuming nonnegative rounded results no
larger than twice the exact result plus one, and specific IEEE-754
signed-zero, gradual-underflow and reordering examples. The 13 results
apply to the encoded formulas. They do not certify a compiler, a wheel,
NumPy ufunc behavior, WStat or the complete Python implementation.

## Differential evidence and limits

[Tests](../../../tests/test_gammapy_sensitivity.py) compare every
objective evaluation for synthetic single and joint spectra. They check
masks, the smallest subnormal, equality with the anchor, zeros, changes
between searches, error handling, original bindings after exceptions,
forced fallback and rejection of a deliberately incorrect prediction.
Packed arithmetic is checked against NumPy through 1,048,576 bins.
The [buffer inventory](../../../tests/test_native_buffers.py) separately
covers misalignment, immutable inputs and mutation.

The [trial replay](qualify.py) records digests of each norm, statistic
and selected state after restoration. The state includes parameter value,
factor, error and freeze status, cached values, response and null maps,
input columns, covariance arrays and two identity relationships. It also
checks search results and state after the estimator exits. The separate
[performance study](METHOD.md) observes the tutorial at 19 checkpoints.
These are finite comparisons. Neither observes all Python object
identities, the timing of temporary destruction, weak references,
tracebacks, allocation failures or every warning source location.
Ephemeral maps and covariance arrays may be replaced a different number
of times. Creation metadata and resulting checksums can change. Full
observational equivalence remains open.
