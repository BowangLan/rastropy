# How much time does copying sky regions save?

[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development338/compare.html) ·
[Inspect every timing](REPORT.md) · [Run a small example](../../scripts.md#selecting-energy-bands-from-sky-regions) ·
[Review the parity checks](PROOF.md)

## The Crab spectrum tutorial

The 107 statements took **103.00 s with Gammapy and Astropy** and
**10.73 s with Rastropy**. Across eight hosts, the median paired speedup
was **9.47×** with a 95% bootstrap interval of 9.22–9.81×.
Compare bars within each row. Shorter is faster.

<picture>
  <source media="(max-width: 640px)" srcset="tutorial-mobile.svg">
  <img src="tutorial.svg" alt="Gammapy with Astropy, prior Rastropy and Rastropy with region copies. Compared with Gammapy, the full tutorial ran 9.47× as fast, both flux estimators 14.81× and their 41 energy selections 1.13×.">
</picture>

**Gammapy** selects energy bins and uses Python's deep copy to give
each new geometry its own sky region. **Prior** enables the
[previous Rastropy options](../development337/README.md), including
joint spectrum fitting and batched WStat. **Rastropy** adds
`accelerate_gammapy_regions()`. [Rust](../../../rust/src/region_copy.rs)
copies supported region graphs, preserving shared coordinates. Gammapy
still constructs the geometry and Astropy handles the angle arrays.

The 41 energy selections took **2.33 s** under the previous settings,
longer than the original **1.63 s**. The new option brought them down
to **1.49 s**. That is **1.53×** as fast as Prior and **1.13×** as
fast as Gammapy. Both estimators include these selections. The full
tutorial includes both estimators, so the rows overlap.

Enabling region copies gave **1.040×** for the full tutorial over
Prior. This falls below the study's [5% threshold](METHOD.md).
Switch to **Previous Rastropy** in the interactive chart to isolate
that change. The bars show median times. Ratios come from pairing the
runs on each host before taking the median.

## Selecting 27 energy bins

This separate experiment enables only the region option. Each sweep
selects the 27 original energy bins from a list of spectra. The larger
sizes repeat the four original H.E.S.S. observations. They measure how
the cost grows with list length. Each size uses six rounds on one host.

<picture>
  <source media="(max-width: 640px)" srcset="scans-mobile.svg">
  <img src="scans.svg" alt="Selecting 27 energy bins. Four spectra had noisy stock repeats. With region copies, 16 spectra ran 1.41× as fast and 64 spectra ran 1.35× as fast as Gammapy.">
</picture>

At four spectra the interval comparing two original runs was
0.920–1.090, outside the required 0.95–1.05 range. The chart shows
only the times. At 64 spectra the sweep took **26.62 s** with Gammapy
and **19.88 s** with region copies. See [how inputs are built](SCALING.md).

## How to verify the results

All 64 tutorial visits matched their within-host reference at the
[19 checkpoints](METHOD.md) and on the recorded warnings, streams,
fit statistics, eight plots and five normalized products. All 63
sweeps matched within each size. A separate [state audit](audit.json)
matched 1,281 region copies and 39,818 explicit arguments. The
[proof notes](PROOF.md) distinguish checks of the copy model from
empirical validation of the actual implementation. Only the full
tutorial counts in the [ten-project comparison](../../workflow-timings.md).

From a checkout containing the measured revision, verify the files,
rebuild the timing tables and check the model assumptions with uv.

```sh
study=docs/benchmarks/development338
export PYTHONPATH="$PWD"
uv run --locked python -B "$study/verify.py" --git
uv run --locked python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked python -B "$study/charts.py" --check
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
```
