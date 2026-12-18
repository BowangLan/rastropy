# What batched WStat preserves

## Supported inputs

Use the [Gammapy 2.2 lock](../development292/consumer/uv.lock), a
release extension and the standard synchronous fitter. Run on the main
thread with exclusive access and no callbacks. The scope temporarily
replaces class methods. Leave counts, masks, acceptance, models,
responses, covariance and cache contents alone during a solver call.
Keep NumPy's default floating-point environment. Scans with reoptimization,
custom hooks, priors, penalties and nonstandard classes are outside the
batched contract.

* The [fit scope](../../../src/rastropy/_gammapy_fits.py) checks individual
  WStat eligibility. Fixed profiles and SciPy confidence searches must
  share one linear, dimensionless normalization on one ScaleSpectralModel.
  Each SpectrumDatasetOnOff needs a separate cached evaluator and its own
  counts and mask. The scale and cache anchor must have finite magnitudes
  from 1e-30 to 1e30 on the accelerated path.
* The [batch](../../../src/rastropy/_gammapy_batch.py) needs 2 to 1,024
  distinct observations with the same anchor and width, at most 8,192
  bins per observation and at most 1,048,576 bins total. A materialized
  parent requires the [shared covariance scope](../development320/PROOF.md).
  The parent and both children must be disjoint, owned, writable, aligned
  scalar matrices. The parent variance must be nonnegative. The scan
  revision additionally accepts an int64 parent containing zero. Only the
  children receive new binary64 matrices. An integer parent of 1 or 9
  exercises the fallback.
* A real first evaluation must succeed and its total must match bit for
  bit before the group can run. If a later value is the anchor, the
  reference path refreshes the plans before another admission attempt.
  Changed cache identities, zero, failed numeric guards and unsupported
  groups fall back to the per-observation path or Gammapy. A batch result
  is checked before publishing predictions. The original class method is
  restored on exit, including error exits.

## Reasoning and proof obligations

For each observation Rust computes the scaled signal and the profiled
background. NumPy takes the logarithms, then [Rust](../../../rust/src/wstat.rs)
combines the terms. Flattening is only a storage change. Bin k in row j
of width w uses position jw + k in each plane. Each kept term is appended
in mask order. Reduction starts anew for every observation, including an
empty selection. The outer sum adds observation totals in dataset order.
A single sum across all bins could give a different result through
rounding. The native cancellation test demonstrates this distinction.

[Five Z3 checks](prove.py) prove index bounds and the induction steps
for selection length and prefix equality, the eight-lane tail boundary,
a terminating, disjoint recursive split and preservation of an ordered
addition step given equal input bits. Selection begins with the same empty
sequence, and the outer sums start at positive zero. The abstract steps
allow arbitrary deterministic append and addition functions. No
associativity assumption is needed.

These lemmas require the same sample bits, mask and per-row reduction
tree. They do not establish binary equivalence of the compiled code.
In particular a change in vector length or alignment can change a NumPy
logarithm on a different build. The arithmetic, warning behavior and
pairwise summation implementation still require differential testing.
Matching the initial total alone cannot certify later trials.

The first model lookup updates references to both old covariance arrays.
With a fixed parent, further lookups replace only intermediate child
arrays and repeat the same final error. This relies on no observer
capturing those intermediate arrays. Prediction maps held at entry
must retain their data when the norm changes. Reuse of a newly created
private map assumes that no reference to it escapes between trials.

## Empirical checks

The [observer](audit.py) uses local CPython monitoring events. It records
returns from Datasets.stat_sum during the two original estimator calls,
without changing the objective or solver. In a separate local run we
compared unmodified Gammapy to the [tutorial build](audit.json) and
[scan build](audit-scans.json). All 99 searches and 3,155 trials matched
in order, including scale, factor, error, frozen state and statistic.
The 12,620 observation records check map units and axis names, cache and
prediction data, current and previous parameter arrays, old map references,
selected aliases and covariance matrices. Array checks include type,
dtype, shape, strides, flags and bytes. Warnings match. The archives
retain the resulting hashes and counts. Different hosts can take
different numbers of optimizer steps.

[Tests](../../../tests/test_gammapy_batch.py) exercise repeated values,
zero, negative values, changed inputs between calls, byte order, missing
caches, mixed anchors, incorrect first totals, invalid options, unexpected
keywords, disabled acceleration and restoration of borrowed state.
[Native tests](../../../tests/test_wstat_reduction.py) compare read-only
arrays against NumPy and exercise the inclusive limits of all three
dimensions, masked nonfinite values and overflow of the total.
[Timed visits](METHOD.md) compare selected checkpoints, final statistics,
captured streams, warnings, rendered plots and normalized products.
The smaller scan study checks final state per visit.

Generated names, timestamps, original FITS checksums, every transient
allocation and alias, hidden geometry caches, traceback frames, out-of-memory
behavior, reentrancy and cross-platform parity remain unresolved.

## Recheck the trial audit

Build the corresponding measured revision with
`uv run --locked maturin develop --release --locked`. Use this observer
from the results commit with the measured extension and sources. Prepare
the [locked environment and data](measure.sh) first and set
`GAMMAPY_DATA` to the absolute input directory. Run in separate directories.

```sh
root=$PWD
study=$root/docs/benchmarks/development337
py=$root/docs/benchmarks/development292/consumer/.venv/bin/python
out=$(mktemp -d)
export PYTHONHASHSEED=0 TZ=UTC MPLBACKEND=Agg PYTHONPATH=
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
for arm in stock current; do
    mkdir "$out/$arm"
    (cd "$out/$arm" && "$py" -sB "$study/audit.py" "$arm")
done
"$py" -sB "$study/audit.py" compare "$out"
```
