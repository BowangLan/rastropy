# What a read of `Datasets.models` changes

The [original property](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/gammapy/datasets/core.py#L180-L199)
can replace covariance arrays and update the normalization error.
The [Rastropy getter](../../../src/rastropy/_gammapy_models.py) combines
those updates. It uses [Rust extraction](../../../rust/src/gammapy_covariance.rs)
twice. Python retains the original classes, array ownership and final
parameter assignment.

## Domain and assumptions

The matched environment runs CPython 3.12.16 on x86-64 Linux, Gammapy 2.2,
Astropy 7.2.4, NumPy 2.5.5 and SciPy 1.18.1 without Ray. Both the
[covariance](../development314/PROOF.md) and
[sensitivity](../development292/PROOF.md) profile checks must pass.
Use the main thread, normal floating-point settings and exclusive access
to ordinary, unmodified Gammapy objects. Preserve module bindings, model
definitions, parameter descriptors and imports throughout the scope.
The guards check selected identities and source files. They cannot detect
arbitrary monkeypatching, reentrancy or corrupted private state.

* A plain `Datasets` holds a list of 1 to 1,024 `SpectrumDatasetOnOff`
  objects with no dataset collection penalties. Each row holds exactly
  the same single `SkyModel` by identity. That model has only a
  `ScaleSpectralModel` with a single parameter `norm`.
* The dataset collection, sky and scale each have covariance for exactly
  that parameter object. Their three existing 1 by 1 native float64
  arrays are distinct, owning, aligned and writable. Magnitudes are at
  most 10²⁰⁰. The parent variance is nonnegative, including negative zero.
  The incoming error is a Python float of magnitude at most 10¹⁰⁰.
* An ordinary unsupported read calls the saved property. Lazy arrays are
  inspected through their existing fields to avoid allocating them during
  rejection. Disabled scopes and changed bindings can bypass dispatch
  counters. This scope changes a class property temporarily. Process-wide
  introspection, tracing, competing patches, concurrent mutation, callbacks,
  allocation failures and asynchronous interruption during a write are
  outside the claim.

## Conditional argument

Write `V` for the parent array and `e` for the incoming error.
Repeated insertions of the identical model into an ordered dictionary
yield one entry. The parameter sequence matches the parent by identity.
The original [stack and block operations](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/gammapy/modeling/covariance.py)
therefore select row and column zero. Any optional clearing on an
`allclose` mismatch precedes an unconditional write of the only cell.
Refreshing a child multiple times with the same value is idempotent
under exclusive access. The original parameter square is finite under
the bound. The implementation calls the original covariance constructor
so that Python computes this square, including underflow, the same way.

| Observable at return | Required value |
|---|---|
| Previously held sky and scale buffers | Both contain the incoming `e**2` |
| Parent | Original contents and identity |
| New sky and scale buffers | Separate copies of `V` with all bits preserved |
| Parameter | Same object, error set by the original setter from `np.sqrt(V[0, 0])` |
| Returned collection | Fresh `DatasetModels` containing the original sky |
| Returned covariance | Original parameter, `_data is V` and fresh `_variance` containing the incoming square |

[Z3 obligations](prove.py) establish repeated-key idempotence, a real
arithmetic bound and equality of the modeled final heaps and error.
The heap represents each matrix by a distinct address holding one
arbitrary 64-bit pattern. Fresh allocations correspond up to renaming.
The square and square root are shared uninterpreted functions. Both
outcomes of every modeled clearing decision are possible. Omitting the
old sky write yields a counterexample. This proof assumes the translation
of the source operations, successful allocation, the guards, matching
scalar semantics and disjoint buffers. It does not verify Python, Rust,
NumPy, the FFI, object lifetimes or convergence of the fit.

## Empirical checks and limits

* [Differential tests](../../../tests/test_gammapy_models.py) cover
  repeated updates, retained array references, signed zero, subnormals,
  invalid parents, read-only data, aliases, fallback warnings and
  exceptions, property restoration, optimization, confidence and profiles.
* The [local replay](audit.py) saved pre-read buffers and error, restored
  the same object identities and called the original getter with
  acceleration disabled. All [15,129 accepted reads](audit.json) matched
  its selected state, array bytes, flags, ownership, aliases and error.
  Another 7,402 reads delegated. This local run is outside timing.
* The [installed suite](upstream.py) exercised 11 Gammapy modules.
  [Stock](stock.json) and [scoped](scoped.json) recorded the same ordered
  outcome digest, 165 passes, 51 skips and 22 warnings with multiprocessing
  process IDs normalized. The scoped run used the new path 9,400 times.
  Skips provide no evidence.
* The [complete analysis](METHOD.md) checks selected states and products
  within each host. Fit histories and counts can differ across hosts.
  For [tiled profiles](SCALING.md), `verify.py --direct` uses Gammapy's
  array-level `wstat` and reproduces each observation sum in order without
  calling the fitter. This checks all twelve likelihood values and the
  observed output digest. It shares Gammapy's statistical definition.

Arbitrary model graphs, internal intermediate writes, unobserved solver
state and universal behavioral parity remain unproved. The earlier
[WStat assumptions](../development317/PROOF.md) still apply to the fit scope.

## Recheck from the checkout

Build the release extension under `src/rastropy` and use the locked consumer.

```sh
study=docs/benchmarks/development320
consumer=docs/benchmarks/development292/consumer
uv sync --locked --python 3.12.16
uv run --locked --no-sync maturin develop --release --locked
uv sync --locked --project "$consumer" --python 3.12.16
export PYTHONPATH="$PWD/src:$PWD" MPLBACKEND=Agg
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
"$consumer/.venv/bin/python" -B "$study/verify.py" --direct --git
"$consumer/.venv/bin/python" -B -m pytest -q tests/test_gammapy_models.py
unset GAMMAPY_DATA
out=$(mktemp -d)
for arm in stock scoped
do
  uv run --locked --no-sync --project "$consumer" --with pytest-astropy-header==0.2.2 \
    python -B "$study/upstream.py" "$arm" "$out/$arm.json"
  cmp "$out/$arm.json" "$study/$arm.json"
done
```

The Git check needs history through both measured revisions. The local
replay needs the absolute `GAMMAPY_DATA` directory with the
[seven pinned files](../development292/inputs.json). In a new empty
directory run the consumer interpreter and `audit.py` by absolute path.
Its assertions compare the paths in one process. Native hashes and trace
digests can differ across builds.
