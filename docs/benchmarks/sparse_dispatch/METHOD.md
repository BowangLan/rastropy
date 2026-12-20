# Does dispatch overhead matter when a light curve has 8–22 visits?

The [original survey](../variability/METHOD.md) screens two million
**simulated** light curves using the visit times and relative errors of one
NEOWISE galaxy. This comparison fixes the input, Rust solver, public
call signature and detection code. Only the Python checks deciding which
path a call takes differ between the two Rastropy versions.

[Original data and acknowledgments](../variability/METHOD.md#observing-template) ·
[Current dispatch](../../../src/rastropy/stats/_events.py) ·
[Validation](../../../tests/test_block_bindings.py) ·
[Schedule](study.py) · [Launcher](measure.sh)

## Decisions made before measuring

* Use the [same visit function](../variability/visit.py) in every process,
  with one untimed warm-up draw, then **all** the measured draws. Compare
  every outcome, including the warm-up, with the original archived input,
  label, edge and detection hashes and classification counts. Reject any
  change, unexpected warning, fallback, mutation or incomplete trial.
* Run the unchanged [worker](../variability/run.py) in six interpreters on
  one logical CPU. Two load stock Astropy only. Two use the earlier
  [Rastropy dispatcher](https://github.com/BowangLan/rastropy/blob/dbea6ac00e8c70537d7c09e3a935498d5f30756c/src/rastropy/stats/_events.py).
  Two load the current wheel. For the earlier pair copy the installed
  tree to an isolated comparison directory and restore just that Python
  file from Git. This comparison directory is for timing only. One wheel
  build, identical extension bytes, no cached Python bytecode. Check the
  source of every installed module before and after the run. Pin versions,
  variables, per-process CPU affinity and the Rust release profile as in
  the [launcher](measure.sh) and [hosted workflow](../../../.github/workflows/sparse-dispatch.yml).
* For each block of six draws, randomly relabel and reorder rows of a
  balanced six-treatment design. Keep the leading two or four rows of the
  last square to preserve the original sample sizes. Across a tier, each
  arm occupies each position either ⌊N/6⌋ or ⌈N/6⌉ times. The same holds
  for each ordered pair of adjacent arms within a draw. Use seed 3882026.
  Ignore the fixed-order warm-up for all timing summaries.
* Compare stock versus current, earlier versus current and stock versus
  earlier separately. **Primary endpoint** is the paired wall-time ratio
  for stock versus current over all five lengths on two million curves.
  It includes the Python loop, fit, creation of each output array,
  segmentation and signal detection. It excludes I/O, import and build
  time, simulation, truth matching, validation and disposal. Also report
  process CPU seconds, fit-only clocks and high-water RSS. RSS includes
  setup and validation. Totals sum raw intervals from the first process
  per method. Those totals need not have the same ratio as paired medians.
* Resample complete matched draws 10,000 times with seed 3882026. Report
  the median paired ratio and linear 2.5th and 97.5th percentiles of
  bootstrap medians. For each comparison and clock, withhold the speed
  claim unless both methods' independent repeat intervals lie entirely in
  [0.95, 1.05]. Faster requires median > 1.05 and lower bound > 1.
  Slower requires median < 0.95 and upper bound < 1. Otherwise report
  inconclusive. Require lower bound ≥ 100 for a 100× claim. Use the
  [shared implementation](../record_checks.py). Retain every sample and
  report unstable clocks. Secondary comparisons by length, clock and scale
  are exploratory. No multiplicity correction or between-host inference.

| Tier | Curves per length per draw | Measured draws | Curves per method per process |
| --- | ---: | ---: | ---: |
| Medium | 400 | 8 | 16,000 |
| Large | 2,000 | 20 | 200,000 |
| Super | 4,000 | 100 | 2,000,000 |

The different tiers run on different hosts. Each length uses a separate
seed within a draw. Across tiers the seed rule is reused, so these totals
do not count independent surveys. The simulated noise and injections, a
known zero baseline and the use of one galaxy's sampling limit external
validity. The [ten-project test](../../workflow-timings.md) is unchanged.

## What must stay equivalent

The [short-curve argument](../variability/PROOF.md) still applies. The
new Python checks load the live attributes on every call and compare by
identity. Missing or replaced dependencies decline acceleration. The
model's standard fields, runtime versions, error settings, backend,
scoped owner, extension functions and hardware mode remain live checks.
The public entry point uses Astropy to construct the model and handle
unsupported calls.
The tests replace or remove bindings, exercise scoped and direct routes,
and compare input bytes, return layout, warnings and exceptions.

For a Python binary64 prior with finite lower and upper bounds, satisfying
both ordered comparisons implies finiteness. NaNs are unordered and
neither infinity can satisfy both. The positive explicit-prior lower
bound is strict. The gamma and p0 bounds are inclusive. The NumPy scalar
path keeps the reference scalar operations and prior precedence.

A candidate short call must have the original model state, three plain
equal-length one-dimensional native float64 arrays, a writable value array,
2–256 samples and an admitted prior. Shape and dtype imply the general
real-array checks. With two or more elements, contiguous float64 storage
implies stride 8. The [Rust checks](../../../rust/src/measure_blocks.rs)
verify lengths, contiguity, alignment, non-aliasing with the write, ranges
and strictly increasing times before the first write. Rejection returns to
the ordinary checks and can still use the general solver. Writable zero
and partial strides, including negative strides, exercise that boundary.

These implications are conditional on the same runtime and valid-buffer
assumptions as the original analysis. Differential tests and survey
hashes provide empirical evidence. They cannot prove equivalence under
arbitrary monkeypatches, side effects during attribute lookup, mutation
by a concurrent thread, corrupt buffers or untested software versions.
Floating-point status flags and tracing are outside the comparison.

## Reproduce

From the measured revision in a clean full clone, select a fresh directory.

```sh
bash docs/benchmarks/sparse_dispatch/measure.sh /tmp/dispatch-check smoke
bash docs/benchmarks/sparse_dispatch/measure.sh /tmp/dispatch-run super
```

The smoke run checks all six routes on 400 new simulated curves per
process. It has no archived comparison or reportable timing. The super
run executes twelve million timed fits plus warm-ups.
