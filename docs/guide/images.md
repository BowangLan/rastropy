# Detector images, plots and mosaics

[Rastropy](../../README.md) · [All guides](README.md) · [Time these calls locally](../benchmarks.md#make-a-local-comparison)

- [Image display limits](#image-display-limits)
- [How fast is ZScale?](#how-fast-is-zscale)
- [How fast is CCD arithmetic?](#how-fast-is-ccd-arithmetic)
- [How fast is cosmic-ray removal?](#how-fast-is-cosmic-ray-removal)
- [Plots and light curves](#plots-and-light-curves)
- [How fast is displaying a FITS image?](#how-fast-is-displaying-a-fits-image)
- [How much faster are sky maps and light curves?](#how-much-faster-are-sky-maps-and-light-curves)
- [Mosaics and radio cubes](#mosaics-and-radio-cubes)
- [Where does the time go in an image mosaic?](#where-does-the-time-go-in-an-image-mosaic)
- [Smoothing radio images](#smoothing-radio-images)

## Image display limits

### How fast is ZScale?

For **six Palomar bias frames**, computing a shared display range took
**29.98 ms in Astropy and 1.15 ms with Rastropy**. The whole job,
from opening the files to closing a grayscale PNG, took **140.70 ms
and 83.61 ms**. The two runs wrote identical files.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development375/overview-mobile.svg">
  <img src="../benchmarks/development375/overview.svg" alt="Six Palomar frames. One shared ZScale fit sped up 26.11× and the complete preview 1.68×. With six individual fits, the limits sped up 5.70× and the preview 1.59×.">
</picture>

```python
from astropy.visualization import ZScaleInterval
import rastropy as rt

# cube has shape (6, 4128, 2080) and dtype uint16.
original = ZScaleInterval().get_limits(cube)
with rt.accelerate_image_limits():
    accelerated = ZScaleInterval().get_limits(cube)
```

[Astropy](https://github.com/astropy/astropy/blob/v7.2.4/astropy/visualization/interval.py#L321-L382)
copies valid pixels before taking a sample. [Rust](../../rust/src/zscale.rs)
goes straight to the sampled pixels on unmasked integers. Astropy sorts
them and fits the contrast in both cases. The PNG jobs also use
`rt.accelerate_fits()` to read the images.

If you already slice the integers yourself, keep that comparison in
mind. [A NumPy slice](../benchmarks/development375/outcome.py#L14-L26)
took **1.00 ms** for the same fit. Masked floats require a scan. On a
Hubble exposure with 481,126 flagged pixels, Rastropy was **3.78×**
as fast as the manual approach and **3.77×** as fast as stock Astropy.

[Compare 18 tasks](../benchmarks/development375/README.md) ·
[Try a contact sheet](../scripts.md#zscale-contact-sheets) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development375/compare.html)

## How fast is CCD arithmetic?

Subtracting a background and applying gain to **8.59 million Palomar
pixels** took **74.33 ms with Astropy and 29.92 ms with Rastropy**.
The same call took 55.82 ms with the prior CCD mode on this host.
The new Rust loop checks and computes up to 384 pixels at a time.

```python
import rastropy

# ccd and sky are Astropy CCDData images. gain is in electrons per ADU.
original = ccd.subtract(sky).multiply(gain)
with rastropy.accelerate_uncertainties():
    errors = ccd.subtract(sky).multiply(gain)
with rastropy.accelerate_uncertainties(ccd_arithmetic=True):
    accelerated = ccd.subtract(sky).multiply(gain)
```

**Errors** accelerates the standard deviations. **Prior** and **Current**
also compute pixels in Rust with `ccd_arithmetic=True`. Speedup compares
Current with Astropy. Each clock includes scope setup and teardown on
images already in memory.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development328/calibrate-mobile.svg">
  <img src="../benchmarks/development328/calibrate.svg" alt="Sky subtraction and gain correction with accelerate_uncertainties. Current CCD mode ran 1.84×, 1.97× and 2.47× as fast as Astropy on the medium, large and full frames.">
</picture>

[Compare the four operations](../benchmarks/development328/README.md#individual-operations)
or download the [interactive timings](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development328/compare.html).
Stock repeat timings were unstable for three isolated operations, so
those charts omit the ratios.

The full [31-statement guide](../benchmarks/development328/REPORT.md)
took 81.31 ms with stock packages, 13.11 ms with prior CCD mode and
12.39 ms with current CCD mode. Both Rastropy runs use the default
cosmic-ray filters.
[Supported inputs and parity limits](../benchmarks/development328/PROOF.md)

## How fast is cosmic-ray removal?

**45.47× as fast as stock on the full Palomar exposure.** CCDProc
took **14.49 s** to clean 8.59 million pixels. Rastropy took **1.98 s**
with its default filters and **319.39 ms** with the optional Rust detector.
All three returned identical cleaned pixels and masks on one CPU.

```python
import ccdproc
import rastropy

# ccd is an Astropy CCDData image in ADU. Settings are for this exposure.
original = ccdproc.cosmicray_lacosmic(ccd, sigclip=5, gain=1.1, readnoise=5.0)
with rastropy.accelerate_ccdproc(fused_lacosmic=True):
    accelerated = ccdproc.cosmicray_lacosmic(ccd, sigclip=5, gain=1.1, readnoise=5.0)
```

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development331/regions-mobile.svg">
  <img src="../benchmarks/development331/regions.svg" alt="Stock CCDProc versus Rastropy filters and the fused Rust detector. With accelerate_ccdproc(fused_lacosmic=True), cosmic-ray removal ran 45.29× as fast as stock on 512 by 544 pixels, 48.60× on 1,536 by 1,568 and 45.47× on the full Palomar frame. The reduction guide ran 6.92× as fast as stock but took longer than with the default filters.">
</picture>

**CCDProc** uses the original Astro-SCRAPPY detector. **Filters** runs
its median filters in Rust. **Fused** also runs detection and repairs
in Rust. After the first pass, Rust revisits only regions where a hit
could affect the result. On the full frame this ran **1.49×** as fast as
the earlier Rust detector. Peak process memory was 708.1 MiB
for stock and 377.2 MiB for the fused run.

**Use the default filters for the small guide example.** It needs
one pass. The 31 statements took 11.84 ms with the default filters,
11.77 ms with the previous fused build and 13.05 ms with the new one.
The [project chart](../../README.md#how-fast-are-the-ten-projects) uses the
[default detector with CCD arithmetic](../benchmarks/development328/README.md).

[Compare image sizes and Rust versions](../benchmarks/development331/README.md) ·
[Timing intervals and memory](../benchmarks/development331/REPORT.md) ·
[Supported settings](../ccdproc-spatial.md#tiled-detector)

## Plots and light curves

### How fast is displaying a FITS image?

**Turning 24 Palomar FITS exposures into full-resolution color images
took 4.13 seconds with Astropy and Matplotlib and 1.36 seconds with
Rastropy.** All 206,069,760 pixels matched an
[independent reconstruction](../benchmarks/development354/PROOF.md#checking-the-detector-images).
The clock stops when the color planes are ready in memory. Saving
PNGs would take additional time.

Blue runs the original packages. Teal adds earlier Rastropy settings
for FITS and percentile limits. Red also uses Rust to apply the
square root stretch and look up colors. That last change saved
**1.09 seconds** on the largest job. The Photutils guide uses Gaussian
rendering in place of FITS reading. Its additional gain from the
new scope was only 0.5%, below the 5% reporting threshold.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development354/overview-mobile.svg">
  <img src="../benchmarks/development354/overview.svg" alt="Original packages compared with prior and current Rastropy. Photutils aperture guide 1.12×, FITS to color for one frame 2.59×, eight frames 2.61×, 24 frames 3.05×.">
</picture>

These are the two display calls for a detector array `image`. The
normalization object and palette are the same for both paths.

```python
from astropy.visualization import simple_norm
from matplotlib import colormaps
import rastropy as rt

norm = simple_norm(image, "sqrt", percent=99, clip=True)
cmap = colormaps["viridis"]

# Original Astropy and Matplotlib
intensity = norm(image)
rgba = cmap(intensity, bytes=True)

# Same calls with Rastropy
with rt.accelerate_image_rendering():
    intensity = norm(image)
    rgba = cmap(intensity, bytes=True)
```

The first row includes FITS input and limit selection. The next
two show time spent inside the calls above, summed over 24 exposures.
Each row compares times on its own scale.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development354/super-mobile.svg">
  <img src="../benchmarks/development354/super.svg" alt="24 Palomar frames with stock, prior and current settings. Complete job 3.05×, Astropy ImageNormalize 1.91×, Matplotlib color lookup 1.82×.">
</picture>

[Try a FITS file](../scripts.md#rendering-a-fits-image) ·
[Compare sizes and memory](../benchmarks/development354/README.md) ·
[Download interactive charts](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development354/compare.html) ·
[Assumptions and CPU differences](../benchmarks/development354/PROOF.md)

### How much faster are sky maps and light curves?

**The ZTF map took 1.17 seconds with stock Astropy and Matplotlib
and 0.67 seconds with Rastropy.** Both read the same catalog, project
899,259 positions with Astropy WCSAxes and produce the
[same PNG](../benchmarks/development353/sky/field.png).

The change is in Matplotlib’s automatic legend search. Matplotlib still
chooses the position. Rastropy keeps scatter coordinates in arrays and
uses Rust to count the points under each candidate. The first row
measures the whole job. The next two time individual operations on a
prepared figure or array. **75.35×** applies to ten point counts.
The complete map ran **1.75×** faster.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development353/field-mobile.svg">
  <img src="../benchmarks/development353/field.svg" alt="ZTF field with stock Astropy and Matplotlib versus Rastropy. Full map to PNG 1.75×, legend placement 3.51×, ten point counts 75.35×.">
</picture>

For an existing plot with `ax.legend(loc="best")`, keep the scope
open through the draw. These are alternative ways to save a fresh figure.

```python
import rastropy as rt

# Original Astropy WCSAxes plot with Matplotlib
canvas.print_png(output)

# Same call with Rust point counts
with rt.accelerate_plot_legends():
    canvas.print_png(output)
```

**The full Kepler-69 transit notebook fell from 32.50 to 14.16 seconds.**
Blue shows unmodified Lightkurve, Astropy and Matplotlib. Teal uses
Rastropy for transit searches, clipping, binning, units and FITS.
Red adds the plotting scope, saving another **3.25 seconds** over teal.
The other rows time parts of the same notebook. The masked transit
cell is one of the five scatter cells.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development353/kepler-mobile.svg">
  <img src="../benchmarks/development353/kepler.svg" alt="Kepler-69 with stock packages, prior Rastropy and plotting enabled. Speedups over stock for the full notebook 2.30×, five scatter cells 3.00×, masked transits 3.92×, transit search cells 6.33×.">
</picture>

[Try the same script both ways](../scripts.md#plotting-a-sky-map) ·
[Compare three field sizes](../benchmarks/development353/README.md) ·
[Download interactive charts](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development353/compare.html) ·
[Timing intervals](../benchmarks/development353/REPORT.md) ·
[Parity limits](../benchmarks/development353/PROOF.md)

## Mosaics and radio cubes

### Where does the time go in an image mosaic?

**The complete M17 guide took 13.75 s with Astropy and Reproject
and 5.44 s with Rastropy.** That is **2.53×** on one CPU. The final
coadd alone reached **15.94×** because it reused sky coordinates.
A coadd combines overlapping images into one view of the sky.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development356/breakdown-mobile.svg">
  <img src="../benchmarks/development356/breakdown.svg" alt="Mean seconds for three coadds, plot exports and other work. Astropy + Reproject took 13.74 s (10.13, 3.00, 0.61). Rastropy · WCS took 5.78 s (2.35, 2.92, 0.51). Rastropy · WCS + color took 5.50 s (2.38, 2.57, 0.55).">
</picture>

The bars share a seconds scale. The segments use **means** so the
parts add up. The next chart uses **medians** and paired speedups.
Blue runs the original packages. Teal adds WCS acceleration for
coordinates and image sampling. Red adds Rust color conversion.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development356/guide-mobile.svg">
  <img src="../benchmarks/development356/guide.svg" alt="Astropy and Reproject, prior Rastropy and current Rastropy for M17 · Eight-tile mosaic. Whole guide 2.53×. First coadd 1.96×. Final coadd 15.94×. Save three plots 1.17×.">
</picture>

The [original guide](https://github.com/astropy/reproject/blob/642008f8454b7dc93a494b07650ea571b086d18a/docs/mosaicking.rst#L17-L305)
uses Astropy to project each exposure. Rastropy can [check the return
trip](../../rust/src/wcs_roundtrip.rs), reuse coordinates and
[combine scaling with color lookup](../../rust/src/display.rs) when plotting.
All 36 visits reproduced the reference arrays and PNG, SVG and PDF bytes.

```python
from runpy import run_path
import rastropy as rt

# Run each version in a fresh process with the same local inputs.
run_path("mosaic.py", run_name="__main__")  # Original script
with (
    rt.accelerate_wcs_headers(),
    rt.accelerate_pixel_mappings(
        reproject=True, workers=1, max_bytes=256 * 2**20, bounded_roundtrip=True
    ),
    rt.accelerate_image_rendering(fused=True),
):
    run_path("mosaic.py", run_name="__main__")  # Same script with Rastropy
```

Adding rendering to the WCS settings cut the median guide time from
**5.76 to 5.44 s** and reduced peak memory from **765 to 705 MiB**.
Stock peaked at **630 MiB**. Skip the rendering scope on jobs without
plots. It added 27 ms on the two-image reduction. The bounded return
check remains opt-in because its [numerical assumptions](../benchmarks/development352/PROOF.md)
are still open.

[Compare color calls at three sizes](../benchmarks/development356/README.md) ·
[Switch baselines offline](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development356/compare.html) ·
[Read the paired timings](../benchmarks/development356/REPORT.md)

<details>
<summary>Earlier study of the coordinate return check</summary>

**Eight 2MASS images of the Omega Nebula took 13.12 seconds with
Astropy and Reproject, 6.92 seconds with the previous Rastropy settings
and 5.87 seconds with the bounded return check.** All three ran on one CPU.
The first row covers the whole guide, from local files through three
mosaics and their plots. Both coadds below it are included in that time.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development352/guide-mobile.svg">
  <img src="../benchmarks/development352/guide.svg" alt="Astropy and Reproject versus prior and current Rastropy on eight M17 images. The complete guide ran 2.23× as fast as stock. The first coadd ran 1.96× as fast and the cached final coadd ran 15.15× as fast.">
</picture>

[Reproject](https://github.com/astropy/reproject/blob/v0.21.0/reproject/_wcs_utils.py)
normally maps each pixel back to check that it returns within one pixel.
Astropy still computes the forward projection. On small fields,
[Rust](../../rust/src/wcs_roundtrip.rs) checks the return using geometry.
The two Rastropy configurations differ only in `bounded_roundtrip`.

```python
import rastropy as rt
from reproject import reproject_interp

# One call from the mosaic. Keep the scopes open for all passes.
original = reproject_interp((image, detector), target, shape_out=shape)
with rt.accelerate_wcs_headers(), rt.accelerate_pixel_mappings(
    reproject=True, workers=1, max_bytes=256 * 2**20, bounded_roundtrip=True
):
    accelerated = reproject_interp((image, detector), target, shape_out=shape)
```

The new check made the **first pass 1.66× faster than prior Rastropy**
and the **whole job 1.18× faster**. Both configurations already reuse
coordinates for the final pass. Peak process memory was **631 MiB for
stock and 770 MiB for either Rastropy configuration**. The return check
is opt-in because its numerical error assumptions remain open.

[Try the same script](../wcs-reuse.md#checking-small-fields) ·
[Compare two, four and eight images](../benchmarks/development352/README.md) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development352/compare.html) ·
[Review the error bounds](../benchmarks/development352/PROOF.md)

</details>

<details>
<summary>Earlier study of sampling directly from saved coordinates</summary>

The [M17 guide](../benchmarks/development311/README.md) combines eight
2MASS exposures into a mosaic of the Omega Nebula. The first row includes
reading the files, projecting the images and rendering three plots.
The second row zooms in on the final pass **already included** in the first.
Rust can read the saved coordinates directly on this pass, while sampling
the current image pixels.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development311/guide-mobile.svg">
  <img src="../benchmarks/development311/guide.svg" alt="Eight M17 tiles on one CPU. The full guide ran 1.88× as fast as stock Astropy. The final pass with background matching ran 13.71× as fast.">
</picture>

With header preparation and image sampling enabled on one CPU, peak
memory rose from **631 to 766 MiB**. The [paired results](../benchmarks/development311/REPORT.md)
also compare the previous Rastropy build. Reading saved coordinates
directly sped up the final pass by 1.16×. Its effect on the full guide
fell below the 5% threshold for a gain.

</details>

### Smoothing radio images

For spatial smoothing, pass the callback from `reuse_fft_kernels()`
to `spectral-cube`. The [HI4PI smoothing example](../../examples/hi4pi_smooth.py)
uses Astropy's `convolve_fft` by default. Add `--reuse` for Rastropy.
On the full cube, reading, smoothing and writing took **838 ms with
Astropy and 388 ms with Rastropy**. A specialized NumPy callback took
371 ms. Compare [all three sizes and both baselines](../benchmarks/development315/README.md).

```python
with rastropy.reuse_fft_kernels() as convolve_fft:
    smoothed = cube.spatial_smooth(
        kernel, convolve=convolve_fft, parallel=False, num_cores=1, use_memmap=False
    )
```
