# H.E.S.S. Crab spectrum with Gammapy

[Timings and all eight jobs](REPORT.md) · [What was timed](METHOD.md) ·
[What was checked](PROOF.md) · [Ten project comparison](../../workflow-timings.md)

The full Gammapy 2.2 tutorial took **108.46 s with the original packages
and 33.80 s with Rastropy**. It uses four H.E.S.S. observations of
the Crab Nebula, fits a spectrum and estimates flux in two sets of
energy bins. The paired speedup was **3.21×** with a 95% bootstrap
interval of 3.20–3.26×.

<picture>
  <source media="(max-width: 640px)" srcset="tutorial-mobile.svg">
  <img src="tutorial.svg" alt="Gammapy compared with both Rastropy scopes. Full tutorial 3.21×, both flux estimates 3.81× and remaining time 1.13×.">
</picture>

The first row includes both rows below it. Compare bars within a row.
Each time is a median across eight jobs. Ratios are computed within
each job before taking the median. Adding the median times or dividing
them can give different answers.

## How much does covariance add?

| Configuration | Median elapsed time | Work done in Rust |
|---|---:|---|
| Stock Gammapy | 108.459 s | None |
| Independent stock repeat | 108.405 s | None |
| Sensitivity | 43.731 s | Source normalization trials |
| Both scopes | 33.799 s | The same trials plus covariance block reads and writes |

Enabling covariance sped up the complete analysis by **1.293×**
over sensitivity alone (95% interval 1.262–1.322×). Both accelerated
configurations used the same Rastropy build within each job. The
stock-to-repeat interval was 0.993–1.016×. The [earlier sensitivity
study](../development292/README.md) used different runners and contributes
no timings to this comparison.

Each configuration ran twice per job in fresh processes, once for
warmup and once for timing. All 64 executions matched the stock
observations in their own job, including 19 checkpoints, eight plots,
warnings, streams and five normalized files. Stock fits varied across
hosts. The clock includes all 107 statements and scope setup and
teardown. It excludes interpreter startup, data downloads, intermediate
checks and the final rendering check. This is one downstream workflow
and remains below the 100× target.

## Try it on a fit

Use the optional [locked Gammapy dependencies](../development292/consumer/pyproject.toml)
or install the versions in the [script guide](../../scripts.md#gammapy-spectrum-sensitivity).
The two scopes can run independently. The covariance scope is for a
fixed environment without Ray. Use it on the main thread with exclusive
access to the model. It checks the available bindings and returns to
Gammapy if the package versions, selected parameters or matrix storage
fall outside the supported domain.

```sh
uv run python -m rastropy --scope gammapy-sensitivity --scope gammapy-covariance --audit spectral_analysis.py
```

Here is a small example of the original Gammapy API. Reading a block
makes an independent matrix. Changing a variance and writing the block
back resets correlations with parameters outside the selection. Even
when the difference is inside the comparison tolerance, Gammapy still
writes the new block. In that case the other correlations survive.

```python
import numpy as np
from gammapy.modeling import Covariance, Parameter, Parameters
import rastropy as rt

par = Parameters([Parameter(name, 1.0) for name in ("index", "amplitude", "cutoff")])
original = Covariance(par, [[4, 1, 1], [1, 3, 0], [1, 0, 2]])
group = Parameters([par["cutoff"], par["index"]])

with rt.accelerate_gammapy_covariance(), rt.capture_dispatch() as calls:
    block = original.get_subcovariance(group)
    block.data[0, 0] = 3.0
    original.set_subcovariance(block)

np.testing.assert_array_equal(original.data, [[4, 0, 1], [0, 3, 0], [1, 0, 3]])
print(calls)
```

## What matched

The [untimed shadow run](audit.json) compared 55,683 block reads and
127,314 writes with the installed original methods on equivalent copies.
The entire tutorial used one-parameter and five-parameter matrices.
See [the argument for the updates, empirical evidence and unresolved gaps](PROOF.md).
The [original source](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/examples/tutorials/analysis-1d/spectral_analysis.py)
and observations are fixed by [SHA-256 hashes](../development292/inputs.json).

## How does the matrix size affect performance?

The [scaling experiment](SCALING.md) repeats one observed covariance
matrix on a block diagonal. It measures reading a selected block,
changing one variance and writing the block back. These extra blocks
are simulated. No additional project receives credit.

<picture>
  <source media="(max-width: 640px)" srcset="blocks-mobile.svg">
  <img src="blocks.svg" alt="Gammapy read, edit and write on the hosted runner. Five parameters 5.27×, 50 parameters 3.26×, 250 parameters 1.75× and 1,000 parameters 1.50×.">
</picture>

The local run had unstable stock repeats for all four sizes. The
[hosted repeat](https://github.com/BowangLan/rastropy/actions/runs/50212515621)
passed the control check for each. For 1,000 parameters the full public
operation took 8.19 ms with Gammapy and 5.45 ms with Rastropy. A separate
NumPy calculation with precomputed indices took 4.30 ms. Prepared NumPy
also beat the scope for 50 and 250 parameters. The [report](REPORT.md)
keeps the two hosts separate and includes the stock and NumPy controls.

## Check the public results

Run from the repository root in a full Linux clone. The figure and report
checks use the saved clocks. The `--git` option also checks the measured
source blobs and can be omitted in a shallow clone.

```sh
study=docs/benchmarks/development314
export PYTHONPATH="$PWD"
uv run --locked python -B "$study/verify.py" --git
uv run --locked python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked python -B "$study/charts.py" --check
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
```

For the optional consumer, use the release extension in a checkout synced
with `uv sync --locked --python 3.12.16`. Both environments must use the
same Python ABI. Run the tests and the shadow audit with the commands
below. The audit expects the checked [input tree](../development292/inputs.json)
in `GAMMAPY_DATA` and writes separate local results.

```sh
consumer=docs/benchmarks/development292/consumer
uv sync --locked --project "$consumer" --python 3.12.16
export PYTHONPATH="$PWD/src:$PWD" PYTHONHASHSEED=0 MPLBACKEND=Agg
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
python_path="$PWD/$consumer/.venv/bin/python"
"$python_path" -B -m pytest -q tests/test_gammapy_covariance.py
audit_path="$PWD/$study/audit.py"
(cd "$(mktemp -d)" && "$python_path" -B "$audit_path")
```

For new timed runs, follow the [eight-job protocol](METHOD.md) and the
[hosted scaling recipe](../../../.github/workflows/crab-blocks.yml).
