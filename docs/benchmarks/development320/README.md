# How much faster is the Crab spectrum analysis?

[Timing tables](REPORT.md) · [Test conditions](METHOD.md) · [Parity and limits](PROOF.md)

**108.66 seconds with Gammapy → 17.58 seconds with Rastropy.**
Eight paired runs of the [H.E.S.S. tutorial](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/examples/tutorials/analysis-1d/spectral_analysis.py)
measured a **6.19×** speedup over stock Gammapy 2.2 (95% interval
6.16–6.26×). Each run used four real observations. The first row
includes both rows below it. Each pair of bars has its own time scale.

<picture>
  <source media="(max-width: 640px)" srcset="tutorial-mobile.svg">
  <img src="tutorial.svg" alt="Gammapy to Rastropy speedups. Complete analysis 6.19×, two flux estimates 9.95× and remaining time 1.12×.">
</picture>

Most of the time goes into estimating flux in two sets of energy bins.
Rastropy speeds up sensitivity estimates, covariance updates and
ON/OFF likelihood evaluations. Within the same eight jobs,
adding shared model reads to the [previous scopes](../development317/README.md)
took the median from 20.99 s to 17.58 s, a paired **1.19×** improvement.
The remaining statements showed no clear additional gain.

## What changes in my Python code?

Keep the original Gammapy API. When several spectra use one shared
source with a single normalization parameter, reading `datasets.models`
can repeatedly rebuild the same one-element covariance blocks. Enable
the shared read explicitly. The default covariance scope keeps its
previous behavior.

```python
import rastropy

# Original Gammapy
models = datasets.models

# With Rastropy
with rastropy.accelerate_gammapy_covariance(shared_model=True):
    models = datasets.models
```

These are alternative calls. Both can change the parameter error and
replace model covariance arrays. For an existing analysis script, see
[the command for all three scopes](../../scripts.md#sharing-a-spectral-model).
Use the [pinned environment and input constraints](PROOF.md).

## How does it scale?

The next two charts use **synthetic spectra**. Each spectrum repeats
the same six measured bins with a precomputed response. The largest
case has 256 spectra and 1,048,576 total bins. Neither chart contributes
another project to the [ten-project comparison](../../workflow-timings.md).

### Reading the models 128 times

<picture>
  <source media="(max-width: 640px)" srcset="lookups-mobile.svg">
  <img src="lookups.svg" alt="Speedup for 128 calls to Datasets.models. Four spectra 18.84×, sixteen 18.32×, sixty-four 16.15× and 256 spectra 11.82×.">
</picture>

### Scanning 12 values of the normalization

<picture>
  <source media="(max-width: 640px)" srcset="profiles-mobile.svg">
  <img src="profiles.svg" alt="Speedup for Fit.stat_profile. Four spectra 6.00×, sixteen 5.45×, sixty-four 4.66× and 256 spectra 4.00×.">
</picture>

The scan also computes the likelihood in every selected bin. With
256 spectra the full scan fell from 2.91 s to 0.73 s. The previous
scopes already took 0.74 s. At that size the new lookup alone gave
no clear extra gain under the [predefined thresholds](SCALING.md).

## Reproduce the figures

Timings are medians. Speedups use the median of within-host ratios,
so dividing the displayed times may give a slightly different answer.
Intervals resample paired runs. The [raw clocks and controls](REPORT.md)
include independent stock repeats and the previous scopes.
Run from the repository root with the locked development environment.

```sh
study=docs/benchmarks/development320
export PYTHONPATH="$PWD"
uv run --locked --no-sync python -B "$study/verify.py"
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
```

For new timings follow the [tutorial](METHOD.md) and
[scaling](SCALING.md) protocols. The [additional checks](PROOF.md)
compare the original getter on the same objects and reconstruct
the profile results from arrays.
