# What the sensitivity checks establish

[Reference package and dataset](../development292/METHOD.md) ·
[Scalar argument](../development292/PROOF.md) · [Grid implementation](../../../src/rastropy/_gammapy_grid.py) ·
[Rust prediction](../../../rust/src/asimov.rs) · [Tests](../../../tests/test_gammapy_grid.py)

## Supported search

Use the locked CPython 3.12.16 Gammapy 2.2 environment with Astropy 7.2.4,
NumPy 2.5.5 and SciPy 1.18.1, a release build and the default numerical
settings. Assume unmodified code, classes and instance behavior, ordinary
memory, no tracing or callbacks and exclusive main-thread access throughout
each synchronous search. The implementation checks selected module hashes,
types, bindings, error settings and floating-point controls. It cannot
establish all these assumptions at runtime.

The [scalar scope](../../../src/rastropy/_gammapy_sensitivity.py)
requires a shared, unfrozen, unitless normalization and a null value of
zero. It retains the checks on evaluator caches, fixed models, map geometry,
acceptance, OFF counts, WStat and the safe mask. Each observation has
1 to 1,024 energy bins, of equal width in array elements across 1 to
1,024 spectra. Inputs with a prior, fit mask or model penalties delegate.
The reference still processes a zero trial and the first positive trial.
It populates caches and does the original unit conversions.

The optional grid additionally needs the estimator's own objective,
100 intervals, ordinary scalar bounds and a supported linear, square-root
or logarithmic scale yielding a finite, strictly increasing binary64 grid
with nonnegative points and at least eight positive values. The first
positive value must match the actual callback. A shared template anchor
in the proposal, an invalid prediction or an unsuccessful comparison
discards the proposal. A nonpositive value, a value over 10³⁰ or a
rejected template cannot use the Rust grid. Any later reference trial
invalidates the saved entries. Reuse requires an exact positive floating
point key in that search. There is no interpolation between trial values.

## Conditional argument

* [Gammapy constructs the grid and selects brackets](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/gammapy/utils/roots.py).
  The wrapper proposes trial keys from those bounds. The original
  function still evaluates the whole grid and calls the original root
  solver. Every callback assigns the input value, invokes the test and
  subtracts the target significance. A cached significance requires
  object identity with that trial's returned statistic. Uncached trials
  use the scalar conversion. Negative statistics can occur through
  cancellation. The batch accepts significances only for statistics in
  [0, 10⁸]. Infinities in the significance can be intentional.
* Rust uses the same routine for each scalar or batched prediction.
  Each signal is computed as positive zero plus template times the
  rounded ratio of trial to anchor. Counts add the nominal background.
  The two destinations are private and separate. The GIL stays held
  and Rust borrows only contiguous aligned arrays. One batch contains
  at most 262,144 trial-bin pairs. Its two binary64 planes take at most
  four MiB. This bound excludes Python, inputs and WStat temporaries.
* The streamed revision slices only between observations. Each slice
  runs the original vectorized WStat twice, selects each observation's
  mask and makes the selected dimension contiguous before summing.
  The two totals accumulate every observation in order, even across
  slices. They never combine partial sums of observations. If each
  masked reduction gives the same scalar bits as the reference and
  floating-point operations have the same behavior in each lane, the
  resulting difference has the same bits. The single-trial cache
  assumptions then apply to the next trial. The plan is discarded at
  return or exception. The temporary root binding is restored on exit
  if it still belongs to this scope.
* [Z3 checks](prove.py) establish bounded indexing and progress, extend
  the scalar cache model and check one step of the ordered accumulation
  under equal terms. They model integer offsets, selected real-valued
  cache transitions and an uninterpreted addition operation. They do
  not verify compiled code, NumPy reduction selection, logarithms,
  SciPy quantiles or the complete Python state machine.

## Observed agreement and open gaps

[The audit](audit.py) runs two fresh interpreters on four H.E.S.S.
observations. It reuses [the original observer](../development292/qualify.py).
For each trial it compares the input normalization, statistic and
[visible state](../../../tests/test_gammapy_sensitivity.py), including
parameter value, factor, error, frozen flag, evaluator values, model
identity checks, covariance values, masks and input arrays. The recorded
state follows null restoration. It also compares search exits, both fit
statistics, warnings and standard output. The [archive](audit.json)
retains per-search hashes and counts. The raw comparison occurs before
summarization. A separate pass compares each proposed statistic against
the prior scalar implementation and each significance with its original
SciPy-backed conversion. Repeated solver endpoints explain why grid
hits can exceed the number of checked distinct proposed cells.

The [timing protocol](METHOD.md) checks the selected outputs of the
entire tutorial on every host. It does not trace each trial on each host.
FITS and YAML comparisons normalize time-dependent fields. Stored digests
cannot reconstitute missing state. The guard checks at the first accepted
point and a point near a statistic of 25 cannot prove all vector lanes.
Different NumPy loops, CPUs or library builds might round differently.
Tests cover masked bins, non-native arrays, unusual magnitudes, a missing
root, mutation between searches, a forced discrepancy and reference
failure recovery. The grid test includes a final one-spectrum slice that
fails after two successful slices. No claim covers concurrent mutation,
resource exhaustion, arbitrary monkeypatching, stack introspection, or
all internal object identities and warning locations.

## Reproduce the trace

Use an empty output path with the measured version, a release extension
and the [seven inputs](../development292/inputs.json). The script can
fetch missing files and verifies their digests. From the repository root
with the locked environments installed, run

```sh
study=docs/benchmarks/development322
export PYTHONPATH="$PWD/src:$PWD" GAMMAPY_DATA="$PWD/benchmark-results/crab-inputs"
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1 PYTHONHASHSEED=0 MPLBACKEND=Agg TZ=UTC
uv run --locked --project docs/benchmarks/development292/consumer \
  python -B "$study/audit.py" "$(mktemp -d)/comparison"
```

The fresh comparison requires equality on its own host. Binary digests,
source revisions and platform-specific results may differ across hosts.
