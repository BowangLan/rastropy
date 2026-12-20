# Astropy vs. Rastropy for ZScale

A shared range for **six Palomar bias frames** took **29.98 ms with
Astropy and 1.15 ms with Rastropy**. Starting from the FITS files and
writing a PNG took **140.70 ms and 83.61 ms**. The second pair also
accelerates FITS reads.

<picture>
  <source media="(max-width: 640px)" srcset="overview-mobile.svg">
  <img src="overview.svg" alt="Six bias exposures. A shared display range is 26.11× faster and the complete job is 1.68× faster. Fitting six ranges gives 5.70× and 1.59× respectively.">
</picture>

Choose a shared range to compare detector levels directly. Separate ranges
let each image use more shades of gray. The rows compare the same choice
on each side. Shorter bars mean less time. Each row has its own scale.

[Download the offline chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development375/compare.html)
· [Median times and intervals](REPORT.md)
· [Inputs and procedure](METHOD.md)
· [What is proven](PROOF.md)
· [Hosted run](https://github.com/BowangLan/rastropy/actions/runs/50630775867)

## Which line changes?

For a cube of six 4,128 × 2,080 unsigned 16-bit images, fit a shared
range to all 51,517,440 pixels.

```python
from astropy.visualization import ZScaleInterval
import rastropy as rt

original = ZScaleInterval().get_limits(cube)
with rt.accelerate_image_limits():
    accelerated = ZScaleInterval().get_limits(cube)
```

[Astropy 7.2.4](https://github.com/astropy/astropy/blob/v7.2.4/astropy/visualization/interval.py#L321-L382)
filters a flat copy down to a sample of at most 1,000 pixels by default.
[Rust](../../../rust/src/zscale.rs) gathers those same words directly
when all pixels are integers without a mask. On floating images or
masked arrays it first counts valid pixels by block. The [adapter](../../../src/rastropy/_zscale.py)
hands the sample back to Astropy for sorting, line fitting and rejection.
Each timer includes entering and leaving the scope.

## Does a NumPy slice work too?

Yes, on unmasked integer images. For the same six biases the following
manual rewrite took **0.998 ms**, slightly ahead of the drop-in scope's
**1.145 ms**. On all eight in-memory integer cases the rewrite won.
Most of the gain over stock comes from skipping a full image copy.

```python
# Assumes an unmasked, C-contiguous integer array and the default sample count.
flat = cube.reshape(-1)
stride = max(1, flat.size // 1000)
limits = ZScaleInterval().get_limits(flat[::stride][:1000])
```

If pixels can be invalid, sampling before removing them can select the
wrong pixels. Our [manual control](outcome.py#L14-L26) checks validity
first. On Hubble ACS with 481,126 flagged pixels it took **12.89 ms**
against **3.40 ms** for Rastropy. All four floating-point cases favored
the Rust sampler over the manual control.

<picture>
  <source media="(max-width: 640px)" srcset="manual-mobile.svg">
  <img src="manual.svg" alt="Rastropy is slower than the hand-sliced Astropy control on three integer workloads and faster for the masked Hubble image and TESS cube.">
</picture>

## What changes with size and pixel type?

The in-memory speedups over stock range from **1.30×** for Horsehead
to **99.24×** for a shared fit across a 206-million-pixel mixed stack.
That stack is a **stress test**. Putting flats, science images, biases
and darks on one scale can obscure detail. With individual ranges on
the same exposures the speedup was **6.09×**.

<picture>
  <source media="(max-width: 640px)" srcset="integer-mobile.svg">
  <img src="integer.svg" alt="Integer ZScale speedups rise from 1.30× on Horsehead to 4.98× on VV124, about 13× on three frames, 26.11× on six and 99.24× in the mixed stress test.">
</picture>

<picture>
  <source media="(max-width: 640px)" srcset="float-mobile.svg">
  <img src="float.svg" alt="ZScale on floats vs. Astropy. Hubble ACS 3.96× without flags and 3.77× with flags, TESS 2.73× for one image and 6.22× for ten.">
</picture>

## How much time does the whole job save?

The [contact sheet script](../../../examples/zscale_sheet.py) reads
the exposures, computes the limits, subsamples the images for display
and saves a new grayscale PNG. Each method writes an identical output
for the same job. The combined scopes sped up these jobs by **1.30× to
1.68×** over stock. For the six biases the display scope by itself
took **111.50 ms**, the FITS scope alone **113.52 ms** and both
together **83.61 ms** with one shared fit.

<picture>
  <source media="(max-width: 640px)" srcset="previews-mobile.svg">
  <img src="previews.svg" alt="FITS to PNG with both scopes. One VV124 exposure 1.30×, six biases 1.68× shared and 1.59× separate, mixed 24 exposures 1.61× shared and 1.58× separate, ten TESS frames 1.52×.">
</picture>

<picture>
  <source media="(max-width: 640px)" srcset="fits-mobile.svg">
  <img src="fits.svg" alt="The same six complete jobs, comparing the FITS scope alone with both scopes. Adding ZScale helps in each case.">
</picture>

## Evidence and limits

* All 18 main comparisons improved over stock. **None cleared 100×.**
  One hand-sliced control, the sheet with separate ranges for six biases,
  failed its repeat check. The [report](REPORT.md) withholds the four
  ratios involving that control. It keeps all observed times.
* The [hosted run](https://github.com/BowangLan/rastropy/actions/runs/50630775867)
  executed 11,904 measured invocations and 31,168 fits, including 2,400
  complete jobs reading 28,400 frames. The six jobs passed exact checks
  on encoded PNG bytes and decoded pixels. [The verifier](verify.py)
  checks provenance, dispatch, results and trial order and rejects 702
  deliberate corruptions of the records.
* [Independent stock fits on a second machine](other-host.json) used
  the same pixel and sample hashes. Three upper limits among the 40
  in-memory fits differed across hosts, by one representable step on
  Hubble and four on two individual frames in the mixed stack. The
  corresponding PNGs remained identical. The [same-host checks](PROOF.md)
  require exact agreement between methods. They provide no guarantee
  of bit-for-bit reproducibility across machines.
* [19 sites in 16 public notebooks](forms.json) motivated the API and
  contrast choices. The jobs illustrate display operations. Their counts
  do not change [the ten-project assessment](../../workflow-timings.md).

## Verify the saved results

Use [the procedure](METHOD.md#reproduce) for a fresh measurement. To
recheck the saved records use a clone with the timed commit available.

```bash
study=docs/benchmarks/development375
export PYTHONPATH="$PWD"
uv run --locked --no-sync python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
node "$study/check_chart.mjs"
```

For prepared inputs, run [the examples](check_examples.py) and the
[second-host comparison](other_host.py) with the environment from
`measure.sh`. Set `out` to its output directory.

```bash
PYTHONPATH="$out/site:$PWD" "$out/tools/bin/python" -Bs "$study/check_examples.py" "$out"
PYTHONPATH="$PWD" "$out/tools/bin/python" -Bs "$study/other_host.py" "$out"
```

**Data credit** · Erik Tollerud and Matthew Craig, 2019,
[Palomar Large Format Camera frames](https://doi.org/10.5281/zenodo.3254683)
(CC BY 4.0), Digitized Sky Survey, NASA/ESA Hubble, MAST and NASA TESS.
[Identifiers, archives and selection](METHOD.md#sources-and-independent-checks).
