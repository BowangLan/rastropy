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

## Results

**The stock notebook reproduced both historical vectors on one
machine.** In [job B](https://github.com/BowangLan/rastropy/actions/runs/49751731401/job/153264536030)
both libraries defaulted to SkylakeX. Using that default gave the
[later stock result](lens.json). Switching NumPy's library to Haswell
and then SciPy's, leaving NumPy CPU dispatch unchanged, gave the
[earlier stock result](../development280/lens.json) byte for byte.
All eight workers agreed on the posterior, final RNG state, mocks,
grid trace, percentiles, plot and all other recorded outcomes.

The [eight configurations](blas-b.json) produced six unique vectors.
These are the twelve comparisons changing one setting at a time.

| Setting changed | Tag pairs | Counts of changed values in that order | Largest binary64 distance |
|---|---|---|---:|
| NumPy OpenBLAS | 000→100, 001→101, 010→110, 011→111 | 3,382 / 3,383 / 3,397 / 3,398 | 2 steps |
| SciPy OpenBLAS | 000→010, 001→011, 100→110, 101→111 | 30 / 30 / 30 / 30 | 1 step |
| NumPy dispatch | 000→001, 010→011, 100→101, 110→111 | 1 / 1 / 0 / 0 | 1 step |

On the path 000→100→110, ten entries changed twice and nine of those
returned to their initial value. This leaves 3,393 changed entries
out of 10,000 between the endpoints. A joint change of the two BLAS
settings is sufficient on this host. Neither BLAS setting alone
reproduced the earlier vector. The historical jobs did not record
which kernels actually ran.

[Job A](https://github.com/BowangLan/rastropy/actions/runs/49751731401/job/153264535541)
and job B both reported AMD EPYC 9V74. [Job A's record](blas-a.json)
shows only X86_V3 and two Haswell defaults. Job B also reported
X86_V4 and AVX512_ICL. Model name alone could not predict the
dispatch settings. A [local stock replay](blas-local.json) also
reported only X86_V3 and two Haswell defaults. The first local probe
terminated with status 143 without a result. Its single unscored
retry completed. Both single-configuration machines reproduced the
earlier stock result.

The [verifier](check_blas.py) checks all ten records, the raw arrays,
library identities, available combinations and comparisons. It also
rejects eight altered records per job. After installing the main
project dependencies, rerun the checks from the repository root.

```sh
export PYTHONPATH="$PWD:$PWD/docs/benchmarks/development280"
uv run --locked --no-sync python -B docs/benchmarks/development281/check_blas.py
```
