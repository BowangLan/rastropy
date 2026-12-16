# Does library dispatch change the stock notebook?

This unscored follow-up tests whether changing the underlying math
libraries on the **same machine** can reproduce the distinct vectors
seen in the [cross-host comparison](README.md#reproducibility-across-machines).
It uses only the reference packages. No Rastropy installation is required.

## Design

Use two Linux runners, the locked Python 3.12 consumer, a single
logical CPU and one numerical thread. The x86-64 Linux wheels for NumPy
and SciPy load separate OpenBLAS libraries. Vary three choices in fresh
processes, in the order of the digits in each record's tag.

| Position | 0 | 1 |
|---|---|---|
| First | Default NumPy BLAS | Haswell NumPy BLAS |
| Second | Default SciPy BLAS | Haswell SciPy BLAS |
| Third | Default NumPy dispatch | Disable higher targets through `NPY_DISABLE_CPU_FEATURES` |

The [probe](blas_probe.py) detects active targets in a separate process
first. It requires x86-64-v3, never enables a higher level, and omits
a choice when it duplicates the host default. For each combination,
set `OPENBLAS_CORETYPE` separately at NumPy import and SciPy linear
algebra import. Verify each loaded library via its reported core name
and binary digest before and after the notebook. Clear the override
before executing the notebook. Check NumPy's reported dispatch targets
independently. Use the original seed and full sampler. Do not fit a
performance model or time these comparisons.

Require unchanged posterior, grid trace and other observations for
each replay. Verify each log probability vector against the complete
[retained arrays](replays.json) if its hash appears there. Save any
unseen vectors. Compare only pairs differing in a single digit when
attributing a change to a setting. A matched pair reproducing both
historical hashes demonstrates sufficiency under these conditions.
It cannot recover the unrecorded BLAS settings of past jobs or
identify a specific arithmetic instruction. Failure to reproduce a
hash leaves the cause unresolved.

## Reproduction

In a clean checkout with uv on a compatible host, run

```sh
bash docs/benchmarks/development281/blas_probe.sh "$(mktemp -d)"
```

The [launcher](blas_probe.sh) downloads the original notebook, checked
against its published hash on every replay. The output directory contains
the worker records, raw binary64 arrays and `sweep.json`. On a machine
with only the baseline targets the sweep has one record, which cannot
identify a dispatch effect.
