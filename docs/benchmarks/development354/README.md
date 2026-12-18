# Astropy image rendering on Palomar CCD exposures

**24 FITS images became full-resolution color planes in 1.36 seconds
with Rastropy and 4.13 seconds with stock Astropy and Matplotlib.**
The same job took 2.45 seconds with Rastropy's earlier FITS and
percentile settings. The new normalization and palette code saved
another 1.09 seconds. All 206,069,760 pixels agreed with an
[independent reconstruction](PROOF.md#checking-the-detector-images).

[Download interactive charts](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development354/compare.html) ·
[Timings, memory and intervals](REPORT.md) · [Protocol](METHOD.md) ·
[Parity and limits](PROOF.md) · [Try one FITS image](../../scripts.md#rendering-a-fits-image)

Open the saved HTML in a browser. Select the number of frames to see
the two calls within that job. Choose **Prior Rastropy** to isolate
the effect of adding the rendering scope.

## What changed?

[Astropy image normalization](https://docs.astropy.org/en/stable/visualization/normalization.html)
scales detector samples to intensities. A [Matplotlib palette](https://matplotlib.org/stable/api/_as_gen/matplotlib.colors.Colormap.html)
then supplies the color of each pixel. The [runnable example](../../../examples/ccd_rgba.py)
keeps both original calls. The scope enables guarded Rust kernels
for the arithmetic and the palette lookup. It applies to other
eligible calls in the same context too.

```python
from astropy.visualization import simple_norm
from matplotlib import colormaps
import rastropy as rt

# Use the same detector image for both paths.
norm = simple_norm(image, "sqrt", percent=99, clip=True)
cmap = colormaps["viridis"]

original = cmap(norm(image), bytes=True)
with rt.accelerate_image_rendering():
    accelerated = cmap(norm(image), bytes=True)
```

Use `--scope image-rendering` with an existing script. The accelerated
paths need the pinned Astropy 7.2.4 and Matplotlib 3.11.2 stack.
Missing or invalid limits, other stretches and incompatible arrays
go through the original methods. See the [precise domain](PROOF.md).

## Full jobs

Blue shows the original packages. Teal enables percentile selection
plus Gaussian rendering for the guide or FITS acceleration for the
exposures. Red adds the new rendering scope. Each row uses its own
scale. Shorter bars are faster. The right-hand figure compares red
with blue using the median ratio within matched rounds.

<picture>
  <source media="(max-width: 640px)" srcset="overview-mobile.svg">
  <img src="overview.svg" alt="Full jobs compared to stock. Photutils guide 1.12×, FITS to RGBA for one exposure 2.59×, eight exposures 2.61× and 24 exposures 3.05×.">
</picture>

The [Photutils aperture guide](https://github.com/astropy/photutils/blob/08f0104dacaf205a85692ec64367ff4b861e9981/docs/user_guide/aperture.rst#L1004)
already ran in **392.00 ms** with prior settings. Adding rendering
gave **390.18 ms**, an inconclusive 1.005× [1.001, 1.007] against that
baseline. The complete guide includes aperture photometry, local
background estimation, two synthetic scenes and four file renders.
Only this guide counts in the [ten-project comparison](../../workflow-timings.md).
The 24-round result remains far below the 100× target. The [stock CPU
check](PROOF.md#why-the-stock-image-changed) explains why exact comparisons
use the same machine.

## Where does the time go?

These are [Palomar Large Format Camera exposures](https://doi.org/10.5281/zenodo.3254683)
from Erik Tollerud and Matthew Craig (2019, CC BY 4.0).
Each image has 4,128 rows and 2,080 columns. We select the central
99% interval independently for each full image and retain all
32-bit RGBA planes in memory for a viewer. The top row includes
FITS reads, limits, context entry and exit, and both following rows.
The two nested clocks sum the time spent in each call across the input
frames. The optional PNG exports in the example come after timing.

### One science exposure

<picture>
  <source media="(max-width: 640px)" srcset="medium-mobile.svg">
  <img src="medium.svg" alt="One frame, 8.6 million pixels. Full job 2.59×, ImageNormalize 1.70×, color lookup 1.74×.">
</picture>

### Eight science and flat-field exposures

<picture>
  <source media="(max-width: 640px)" srcset="large-mobile.svg">
  <img src="large.svg" alt="Eight frames, 68.7 million pixels. Full job 2.61×, ImageNormalize 1.85×, color lookup 1.69×.">
</picture>

### All 24 exposures including darks

<picture>
  <source media="(max-width: 640px)" srcset="super-mobile.svg">
  <img src="super.svg" alt="All frames, 206.1 million pixels. Full job 3.05×, ImageNormalize 1.91×, color lookup 1.82×.">
</picture>

Full-resolution color alone occupies about 786 MiB. Peak resident
memory in the separate full-stack audit fell from 1,138 MiB to
1,008 MiB. Input, scalar setup and memory use contribute to the
elapsed time. The time ratios above apply to this dataset and host.

## Verify archived results

From a checkout with Rust, uv and Node, use the following commands.
Omit `--git` in a shallow clone without the measured revision.
The checks use local records without downloading science data.

```bash
study=docs/benchmarks/development354
uv sync --locked --python 3.12
export PYTHONPATH="$PWD"
uv run --locked --no-sync python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
node "$study/check_chart.mjs"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -B -m pytest -q tests/test_display_charts.py
```

## Repeat the timings and pixel checks

Use a Linux checkout with history. The [timed revision](https://github.com/BowangLan/rastropy/tree/1731f9faf0c07a262738eb168d9c992a2732b512)
pins both protocols. The script builds release wheels with uv and
Maturin, downloads and verifies inputs and pins workers to one logical
CPU. Specify `PHOTUTILS_GUIDE` or `LFC_ARCHIVE` to use a local file.
Each output directory must be new. Local runs record their own host
and timings and should have their own hashes.

```bash
work=$(mktemp -d)
study=docs/benchmarks/development354
git worktree add --detach "$work/source" 1731f9faf0c07a262738eb168d9c992a2732b512
(cd "$work/source" && bash "$study/measure.sh" guide "$work/guide")
(cd "$work/source" && bash "$study/measure.sh" detectors "$work/detectors")
export PYTHONPATH="$work/detectors/site:$PWD" MPLBACKEND=Agg
"$work/detectors/consumer/bin/python" -Bs "$study/independent.py" "$work/detectors/frames" | cmp - "$study/independent.json"
```

The additional [boundary check](boundaries.py) uses large arrays
on both sides of the native admission limits. Run it separately with
at least 3 GiB free RAM in the same environment.

```bash
"$work/detectors/consumer/bin/python" -Bs "$study/boundaries.py" | cmp - "$study/edges.json"
```

To repeat the detector checks with NumPy 2.4.6 and stock FITS reading,
keep the same release wheel on the import path.

```bash
uv run --no-project --python 3.12.16 --with numpy==2.4.6 --with astropy==7.2.4 --with scipy==1.18.1 --with matplotlib==3.11.2 python -Bs "$study/independent.py" "$work/detectors/frames" | cmp - "$study/numpy246.json"
```

## Repeat the upstream suites

Use the plotting environment in a fresh shell. The Matplotlib source
checkout provides missing baseline images and verifies the installed
test code. The loop runs the modules in separate Python processes. Compare the two output records after removing just
the dispatch counts.

```bash
work=$(mktemp -d)
study=docs/benchmarks/development354
consumer=docs/benchmarks/development266/consumer
uv sync --locked --python 3.12
uv run --locked --no-sync maturin develop --locked --release
uv sync --locked --project "$consumer" --python "$PWD/.venv/bin/python"
export PYTHONPATH="$PWD/src:$PWD" MPLBACKEND=Agg
uv run --locked --no-sync --project "$consumer" --with pytest==9.2.0 python -B -m pytest -q tests/test_image_rendering.py
git clone --depth 1 --single-branch --branch v3.11.2 --filter=blob:none --sparse https://github.com/matplotlib/matplotlib.git "$work/mpl-src"
git -C "$work/mpl-src" sparse-checkout set lib/matplotlib/tests/baseline_images/test_colors
for arm in stock current; do
  PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 uv run --locked --no-sync --project "$consumer" --with pytest==9.2.0 --with pandas==2.3.3 python -Bs "$study/upstream.py" "$arm" "$work/$arm" "$work/mpl-src"
done
```

The [stock image workflow](../../../.github/workflows/photutils-hosts.yml)
shows how to measure NumPy dispatch in two fresh interpreters with the
same dependencies. This probe requires no native extension.
