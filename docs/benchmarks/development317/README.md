# Fitting the Crab Nebula spectrum

[Full results and raw measurements](REPORT.md) · [Timing protocol](METHOD.md) ·
[Parity and assumptions](PROOF.md) · [Ten projects](../../workflow-timings.md)

The [original Gammapy 2.2 tutorial](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/examples/tutorials/analysis-1d/spectral_analysis.py)
analyzes four public H.E.S.S. observations. It took **108.40 seconds with
the original packages and 20.77 seconds with Rastropy**. The median
within-job speedup was **5.20×** across eight jobs with a 95% bootstrap
interval of 5.10–5.29×. This measures an entire Gammapy workflow using
Astropy, including its file reads and writes.

<picture>
  <source media="(max-width: 640px)" srcset="tutorial-mobile.svg">
  <img src="tutorial.svg" alt="Gammapy versus Rastropy. Full tutorial 5.20×, both flux estimates 7.50× and the remaining work 1.13×.">
</picture>

The first row includes the other two. Shorter bars mean less time.
Each row has its own scale. Taking the median of paired ratios can
give a different answer from dividing the two median times.

## Which change made the difference?

| Configuration | Median time | What ran in Rust |
|---|---:|---|
| Original packages | 108.398 s | None |
| Independent stock repeat | 108.378 s | None |
| Two scopes | 33.736 s | Normalization searches and covariance block operations |
| Three scopes | 20.772 s | The same work plus prediction and background terms inside WStat fits |

The new scope cut the time spent estimating flux in two sets of energy
bins from **26.28 to 13.30 seconds**. The remaining work showed no clear
change between the two accelerated configurations. Adding the fit scope
sped up the complete tutorial by **1.62×** [1.56, 1.63] on the same
build. It handled 21,940 to 22,636 likelihood evaluations per timed job
in Rust and delegated 928 to 936 to the reference.

All 64 processes, including warmups, matched stock on their own host
for the recorded observations. These cover 19 checkpoints, warnings,
streams, two fit statistics, eight plots and five normalized products.
CPU-dependent fits vary. Peak process memory was about 284–285 MiB
for stock and 292–294 MiB for the three scopes.

## Which call changes?

Use the [locked environment](PROOF.md#recheck) without Ray. Keep
Gammapy's original call and wrap it in an explicit scope. Start with
fresh equivalent datasets for independent comparisons.

```python
from gammapy.modeling import Fit
import rastropy

# Original
profile = Fit().stat_profile(datasets, norm)

# With Rastropy
with rastropy.accelerate_gammapy_fits():
    profile = Fit().stat_profile(datasets, norm)
```

The [runnable synthetic example](../../../examples/gammapy_profile.py)
uses ordinary public Gammapy objects. [Run it twice](../../scripts.md#scanning-a-spectral-normalization)
to inspect the dispatch log and compare the results. The
[timed tutorial](worker.py) also enables `accelerate_gammapy_sensitivity()`
and `accelerate_gammapy_covariance()`. Use the fit scope with exclusive
main-thread access, fixed ON/OFF maps and a single scale model per
dataset. See the [full contract](PROOF.md) before using it in a solver.

## How does a 12-value scan scale?

<picture>
  <source media="(max-width: 640px)" srcset="scans-mobile.svg">
  <img src="scans.svg" alt="Fit.stat_profile versus the same call with accelerate_gammapy_fits. Six observed bins 2.49×, 8,192 tiled bins 2.31×, 131,072 tiled bins 2.60×. The million-bin control was unstable.">
</picture>

The six-bin row uses a recorded response, counts and mask from the
tutorial. The larger inputs repeat those bins for a [stress test](SCALING.md).
At 1,048,576 bins median time fell from 920 to 399 ms, but the
stock repeat interval extended to 0.949, below the preset floor of
0.950. The dash marks an inconclusive result.

For prepared arrays, calling Gammapy's `wstat` directly avoids the fit
object, parameter updates and prediction cache. That shortcut beat both
public fits at six and 8,192 bins. At 131,072 bins the accelerated fit
took 50 ms and the array shortcut took 100 ms. See the
[direct comparison](REPORT.md#time-per-complete-scan-in-milliseconds).

## Verify the archived charts

Run these commands at the repository root. Omit `--git` in a shallow
clone without the original measured commit.

```sh
study=docs/benchmarks/development317
export PYTHONPATH="$PWD"
uv run --locked python -B "$study/verify.py" --git
uv run --locked python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked python -B "$study/charts.py" --check
```
