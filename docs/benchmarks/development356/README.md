# Where a sky mosaic saves time

The [Reproject guide](https://github.com/astropy/reproject/blob/642008f8454b7dc93a494b07650ea571b086d18a/docs/mosaicking.rst#L17-L305)
combines eight 2MASS images of the Omega Nebula and saves three plots.
The original Astropy and Reproject run took **13.75 s**. Rastropy
with WCS acceleration took **5.76 s**. Enabling color conversion as
well brought that to **5.44 s**. All times here are medians on one CPU.

[Paired intervals and memory](REPORT.md) · [Parity limits](PROOF.md) ·
[Download the interactive charts](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development356/compare.html)

## Which part changed?

The bars below use mean seconds on one shared scale so the stages
add up. Coadds cover projection, sampling and combining the exposures.
Plot exports cover three calls to savefig. Other work includes file
access and setting up the plots.

<picture>
  <source media="(max-width: 640px)" srcset="breakdown-mobile.svg">
  <img src="breakdown.svg" alt="Mean seconds for three coadds, plot exports and other work. Astropy + Reproject took 13.74 s (10.13, 3.00, 0.61). Rastropy · WCS took 5.78 s (2.35, 2.92, 0.51). Rastropy · WCS + color took 5.50 s (2.38, 2.57, 0.55).">
</picture>

For the next chart, read medians within each row. Blue uses stock
Astropy 7.2.4, Reproject 0.21.0 and Matplotlib 3.11.2. Teal uses
[the previous WCS settings](../development352/README.md). Red adds
the rendering scope. All three steps below the total are included
in that total. Speedups use the median of eight paired ratios.

<picture>
  <source media="(max-width: 640px)" srcset="guide-mobile.svg">
  <img src="guide.svg" alt="Astropy and Reproject, prior Rastropy and current Rastropy for M17 · Eight-tile mosaic. Whole guide 2.53×. First coadd 1.96×. Final coadd 15.94×. Save three plots 1.17×.">
</picture>

The complete guide ran **2.530×** as fast as stock and **1.058×**
as fast as the prior settings. The extra gain came from plot exports,
which improved **1.132×** over the prior settings. The coadd clocks
showed no clear additional gain. In two smaller reductions without
plots, adding the scope changed 431.53 ms to 458.16 ms on two tiles
and 1.043 s to 1.075 s on four. Only the former met the threshold for
a slowdown. Use the rendering scope for plots.

## What changes in the method?

Matplotlib's Colorizer normally creates a normalized image, then
looks up its colors. For a prepared palette and a finite, contiguous,
unmasked float64 plane, Rust can compute each pixel directly.
Matplotlib still initializes the palette. Other inputs follow the
[dispatch rules](PROOF.md).

```python
from matplotlib.colorizer import Colorizer
from matplotlib.colors import Normalize
import rastropy

colorizer = Colorizer(cmap="viridis", norm=Normalize(600, 800))
colorizer.cmap.get_bad()  # Initialize the palette before both calls.
original = colorizer.to_rgba(image)
with rastropy.accelerate_image_rendering(fused=True):
    accelerated = colorizer.to_rgba(image)
```

<picture>
  <source media="(max-width: 640px)" srcset="color-mobile.svg">
  <img src="color.svg" alt="Matplotlib, prior Rastropy and current Rastropy for M17 · Colorizer.to_rgba. 2 tiles 1.04×. 4 tiles 1.82×. 8 tiles 1.99×.">
</picture>

Stock is Matplotlib. Prior uses Rust only for palette lookup. Red
combines scaling and lookup in Rust. On 3,961,800 pixels the original
call took 30.36 ms and the fused call took 15.27 ms. The 1.04× result
on the smallest image fell below the 5% threshold. Compare within rows
because each size used a different host.

The [first test](METHOD.md) charged only the earlier configuration
for importing the rendering module during the extra method call.
Its raw readings remain in the report. This chart uses the separate
[matched test](WARM.md) with both renderers loaded before timing.
All 1,200 measured and warmup conversions matched the independent
stock output for their size. These calls are separate from the guide
and add no votes to the project comparison.

## Check a checkout with uv

Use a full clone for `--git`. Omit that flag for a shallow checkout.

```sh
uv sync --locked --python 3.12.16
export PYTHONPATH="$PWD/src:$PWD"
study=docs/benchmarks/development356
uv run --locked --no-sync python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
node "$study/check_chart.mjs"
uv run --locked --no-sync python -B -m pytest -q tests/test_mosaic_color_charts.py
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --no-project --python 3.12 --with matplotlib==3.11.2 --with numpy==2.5.5 --with scipy==1.18.1 --with astropy==7.2.4 --with pytest==9.2.0 python -B -m pytest -q tests/test_image_rendering.py
```

Use NumPy 2.4.6 for the second differential suite. To repeat the
measurements on Linux x86-64 with Git, Rust and uv, use the measured
revisions and fresh output directories. These scripts fetch the pinned
guide and inputs and build their own environments and release wheels.

```sh
work=$(mktemp -d)
git worktree add --detach "$work/guide" 184191847acbbd9738496f0a87dc6f6a4cd30b4a
git worktree add --detach "$work/warm" ccb1de5970d155c93199ff2fd2ac62624b73bb71
for size in medium large super
do
    (cd "$work/guide" && bash "$study/measure.sh" "$size" "$work/job-$size")
    (cd "$work/warm" && bash "$study/warm.sh" "$size" "$work/calls-$size")
done
```
