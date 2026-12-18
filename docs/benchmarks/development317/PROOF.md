# What the WStat fit comparison establishes

This optimization targets a likelihood inside **Gammapy 2.2**, a consumer of
Astropy. The reference is the original [Fit implementation](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/gammapy/modeling/fit.py),
[MapEvaluator](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/gammapy/datasets/evaluator.py)
and [WStatFitStatistic](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/gammapy/stats/fit_statistics.py).
It keeps Gammapy's parameter updates, optimizer, confidence solver and
profile loop. See the [scope](../../../src/rastropy/_gammapy_fits.py) and
[arithmetic](../../../rust/src/wstat.rs).

## Contract and assumptions

* The measured environment is the [locked consumer](../development292/consumer/uv.lock),
  CPython 3.12.16 on Linux x86-64 with a release build. The scope checks
  Gammapy 2.2, Astropy 7.2.4, NumPy 2.5.5 and SciPy 1.18.1, selected
  source hashes and bindings, standard NumPy error settings and the
  floating-point environment. Use an exclusive, synchronous main-thread fit.
  Assume unmodified library code, ordinary initialized objects, no user
  callbacks, concurrent access, tracing or observation of transient objects.
  Counts, masks, geometry, responses and the spectral shape stay fixed
  throughout each method. Changes **between** methods are allowed.
* Exact `Fit` and `Datasets` types, 1–1,024 `SpectrumDatasetOnOff` entries
  with WStat. Eligible methods are `optimize` with default Minuit options,
  `confidence` with SciPy and `stat_profile` without reoptimization.
  No stored trace, penalties, fit mask or normalization prior. Each admitted
  dataset has one active cached evaluator for a single `SkyModel` with
  a `ScaleSpectralModel` and a dimensionless linear normalization.
* Region maps have shape `(n, 1, 1)` with 1 to 1,048,576 energy bins.
  Counts and acceptances are real integer or floating arrays of at most
  eight bytes per element. The safe mask is Boolean. The template and
  cached predictions are unitless doubles. The native input is a private
  aligned four-row C-order double array. Integer conversion follows the
  reference cast to double, including its loss of integer precision.
* The response is in [0, 10³⁰], ON and OFF counts in [0, 10²⁰] and
  α in [10⁻²⁰, 10¹⁰]. Both the current normalization and anchor have
  magnitude in [10⁻³⁰, 10³⁰]. The signed scale ratio has magnitude in
  [10⁻⁶⁰, 10⁶⁰]. Native rejection applies to the **whole trial**, including
  masked bins. Invalid descriptors, changed bindings, missing caches,
  anchor returns, zeros, invalid roots and required nonpositive log
  arguments leave the evaluation to Gammapy. A private unaligned buffer
  passed directly to Rust raises `ValueError`.

## Conditional reasoning

1. Gammapy runs first for each dataset in each fit method. A plan can
   start only if both its trial prediction and its scalar sum match this
   evaluation byte for byte. The plan records the anchor and cache
   identities. A failed trial returns to the original method before any
   partial native output is installed. The scope discards plans in
   `finally` and restores only bindings it still owns.
2. With a fixed response and these entry conditions the next nonzero,
   non-anchor trial either repeats the cached normalization or predicts
   `template * (normalization / anchor)`. The first change creates a
   fresh map through Gammapy. Later changes use a private map with a new
   owning data array and a new cached parameter vector. The anchor and
   the original template stay in place. Caller-held maps from entry are
   never recycled. Reusing the private map changes intermediate object
   identities. Any callback retaining these objects is outside the contract.
3. Let `p,q` be the counts, `a` the acceptance ratio and `s` the stacked
   signal. Rust retains the signed raw prediction for the map and adds
   positive zero for the stack. With `f = a(1+a)`, `c = a(p+q) − (1+a)s`,
   the profiled background is `b = (c + √(c² + 4fqs)) / (2f)`. For negative
   signal the discriminant can also be written
   `(a(p+q) + (1+a)s)² − 4fps`. The implementation keeps the original
   evaluation order to match rounding. Zero counts select a positive-zero
   coefficient and log argument one. NumPy still evaluates the two logs,
   the original goodness-of-fit correction and the final masked sum.
4. On accepted inputs the signal magnitude is at most about 10⁹⁰,
   `|c| < 10¹⁰¹`, the discriminant magnitude is below 10²⁰³ and
   `|b| < 10¹²²`. Positive finite log arguments have log magnitude below
   746. Consequently the final masked sum has ample overflow headroom
   and the reference finite-value replacement is inert. Cancellation
   can still invalidate a root or log argument in machine arithmetic.

[prove.py](prove.py) checks 12 obligations by asking Z3 for counterexamples.
They cover integer row offsets and disjoint lanes, the real-arithmetic
discriminant, root and log conditions and two conditional cache transitions.
They assume the stated premises. They do **not** prove equivalence of the
compiled programs, IEEE-754 rounding, library logarithms, cache admission,
the full state of a fit or solver convergence.

## Empirical evidence and open gaps

| Evidence | Observation |
|---|---|
| [Differential tests](../../../tests/test_gammapy_fits.py) | Public solver results, input and cache changes, retained references, unsupported calls, exceptions, teardown and native rejection. |
| [Numerical sweep](qualify.py) · [counts](numeric.json) | 840 accepted trials including 419 with negative ratio. Byte comparisons cover 1,100,484 bins and 804,151 selected entries. 228 declined trials and 20 additional invalid final lanes are counted separately. |
| [Local tutorial audit](audit.py) · [record](audit.json) | For each of 22,976 accepted evaluations, restore the prior evaluator dictionary and map data, replay Gammapy, compare and resume the accelerated run. This includes 3,280 negative trials. There were 932 reference calls. |
| [Upstream test observer](upstream.py) · [stock](stock.json) · [scoped](scoped.json) | Seven installed modules, 114 passed and 41 skipped in both interpreters. Same ordered outcome digest and 22 warnings after replacing process IDs in the multiprocessing fork warning. 270 native and 60 original calls in the scoped run. Skipped tests supply no coverage. |
| [Matched tutorial protocol](METHOD.md) | Compares full outputs on each host, independently of the per-trial replay. [Scaling](SCALING.md) checks profile and final prediction digests at four sizes. |

The trial audit checks scalar bytes, selected map and cache bytes, array
types, shapes, strides and flags, geometry class and dimensions, units,
metadata and aliasing with the template. It does not inspect every
transitive attribute. CPU-specific solver traces can differ. Other builds,
arbitrary mutated objects, dependency replacements, out-of-memory failures,
warning stack locations and simultaneous callers remain outside the evidence.

## Recheck

From a [prepared release checkout](METHOD.md) with the extension built in
`src/rastropy`, use the same consumer as the timed study.

```sh
study=docs/benchmarks/development317
consumer=docs/benchmarks/development292/consumer
export PYTHONPATH="$PWD/src:$PWD" MPLBACKEND=Agg
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
uv sync --locked --project "$consumer" --python 3.12.16
uv run --locked --no-sync --project "$consumer" python -B -m pytest -q tests/test_gammapy_fits.py
uv run --locked --no-sync --project "$consumer" python -B "$study/qualify.py" | cmp - "$study/numeric.json"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
out=$(mktemp -d)
unset GAMMAPY_DATA
for arm in stock scoped
do
  uv run --locked --no-sync --project "$consumer" --with pytest-astropy-header==0.2.2 \
    python -B "$study/upstream.py" "$arm" "$out/$arm.json"
  cmp "$out/$arm.json" "$study/$arm.json"
done
```

For the shadow run set `GAMMAPY_DATA` to the absolute directory with the
[seven pinned inputs](../development292/inputs.json) and execute
`audit.py` by absolute path from a fresh empty working directory. Its
assertions compare the two implementations on the same machine. The
native hash and search trace can vary between builds and hosts.
