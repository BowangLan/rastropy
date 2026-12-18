# How much does batching a sensitivity search save?

[Complete timing report](REPORT.md) · [Protocol](METHOD.md) ·
[Parity and limitations](PROOF.md) · [Five-sigma example](../../scripts.md#batching-sensitivity-trials)

Open [compare.html](compare.html) in a browser from a local checkout.
Switch the baseline between the original packages and the previous
Rastropy scopes. The page works offline.

## The H.E.S.S. Crab tutorial

The original [Gammapy analysis](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/examples/tutorials/analysis-1d/spectral_analysis.py)
took **98.96 seconds with stock packages and 13.62 seconds with Rastropy**.
Across eight hosts the median paired speedup was **7.26×** with a 95%
bootstrap interval of 7.12–7.48×. Each row includes the ones below it.
Only the first row contributes to the [ten-project study](../../workflow-timings.md).

<picture>
  <source media="(max-width: 640px)" srcset="tutorial-mobile.svg">
  <img src="tutorial.svg" alt="H.E.S.S. Crab tutorial 7.26×, two flux estimates 13.43× and 41 sensitivity searches 50.29×.">
</picture>

The estimates use four public observations and two different sets of
energy bins. For each of 41 points the estimator searches for the source
strength that reaches a target significance. Rastropy prepares predictions
for many trial strengths in one Rust call. Gammapy still selects the
brackets and runs the solver.

The [previous configuration](../development320/README.md) used scalar
sensitivity trials, shared model covariance and WStat acceleration. On
the same hosts, adding the grid reduced the median for the searches from
3.30 to 1.28 seconds. This gave a further **1.15×** over the previous
configuration on the whole tutorial (95% interval 1.14–1.17×).
The full analysis remains below the 100× target.

For an existing estimator, enable the grid for one synchronous search.
Use exclusive access to the observations and model on the main thread.

```python
import rastropy

with rastropy.accelerate_gammapy_sensitivity(batch=True):
    result = estimator.run(datasets)
```

This enables only the sensitivity optimization. The
[complete command](../../scripts.md#batching-sensitivity-trials) adds the
other two scopes. In the [separate audit](audit.json) all 4,600 observed
trial records matched, including the statistic and recorded parameter
and map state after each trial. Of those, 4,121 used grid entries,
397 used individual Rust predictions and 82 ran through Gammapy.
The [streamed revision](replay-stream.json) reproduced those records.
Across the eight timing hosts the number of individual predictions
varied between 400 and 406. Each process matched its own host's stock
observations. The audit cannot establish parity on every input.

## How the same calculation scales

These [synthetic inputs](SCALING.md) tile six measured H.E.S.S. bins.
Both bars use Rastropy. Scalar evaluates one trial at a time. The grid
uses batches of complete spectra with at most four MiB in the two Rust
prediction planes at once. Each row computes 100 statistics and their
significances from prepared inputs. It excludes fitting and solving.

<picture>
  <source media="(max-width: 640px)" srcset="grids-mobile.svg">
  <img src="grids.svg" alt="Batched versus scalar Rastropy. Four spectra 27.50×, 32 spectra 6.06×, 256 spectra 7.63× and 1,024 spectra 3.15×.">
</picture>

The largest scan covers 104,857,600 trial-bin combinations. It took
9.92 seconds with scalar calls and 3.15 seconds with batching. The
[measurements](REPORT.md#scaling-on-synthetic-data) include the repeat
controls, uncertainty and peak memory. These are four additional tests
of one calculation. They carry no separate project weight.

## Can two CPUs give different answers?

Yes. One [controlled replay](https://github.com/BowangLan/rastropy/actions/runs/50251298575)
ran both calculations on the same CPU, first with the default NumPy
dispatch and then with the X86_V4 and additional AVX-512 targets disabled.
The measured binary64 log target changed from X86_V4 to X86_V3.
At normalization 1.88 in the four-spectrum example, one statistic
differed by a single representable step (about 7.1 × 10⁻¹⁵).
All 400 significance values were identical. In each configuration the
grid matched the independent scalar calculation bit for bit.

See the [two byte records on the same CPU](replay-host.json) and
[local X86_V3 record](replay-local.json). Each data field lists the
hex bytes of 100 pairs of little-endian binary64 numbers in trial order,
statistic first. The local record matched the restricted run. Several
NumPy operations can change together, so this check does not attribute
the difference to one specific function.

## Reproduce the checks

Use a clone with Rust, a C compiler and uv. From the repository root,
the following verifies the archives, checks 192 deliberate corruptions,
rebuilds the tables and figures, and checks the conditional proof.

```sh
set -euo pipefail
study=docs/benchmarks/development322
uv sync --locked --python 3.12.16 --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
export PYTHONPATH="$PWD/src:$PWD"
uv run --locked --no-sync python -B "$study/verify.py"
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
```

To recompute all four synthetic grids against an independent scalar
reference, use one of the recorded NumPy targets on x86-64 Linux.
This step requires the Gammapy environment and can take several minutes.

```sh
consumer=docs/benchmarks/development292/consumer
uv sync --locked --project "$consumer" --python 3.12.16
uv run --locked --no-sync --project "$consumer" python -B "$study/verify.py" --direct
uv run --locked --no-sync --project "$consumer" python -B -m pytest -q tests/test_gammapy_grid.py
```

Use `--git` with the verifier to check historical implementation sources in
a full clone. For a fresh scientific replay see the [state audit](PROOF.md#reproduce-the-trace)
and the [full timing protocol](METHOD.md).
