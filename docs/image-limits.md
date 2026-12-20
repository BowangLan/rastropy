# Display limits for astronomical images

Use `rastropy.accelerate_image_limits()` with
[Astropy visualization intervals](https://docs.astropy.org/en/stable/visualization/normalization.html).
It accelerates `ZScaleInterval.get_limits`, `PercentileInterval.get_limits`
and `AsymmetricPercentileInterval.get_limits`. Astropy's `SimpleNorm`,
`simple_norm`, and `fits2bitmap` also use those methods when given
percentile cuts. The normalization object, stretches and Matplotlib
integration stay with Astropy. Min/max intervals use the reference.

```python
from astropy.io import fits
from astropy.visualization import PercentileInterval, simple_norm
import rastropy

data = fits.getdata("science.fits", memmap=False)
window = PercentileInterval(99.0)
with rastropy.capture_dispatch() as calls, rastropy.accelerate_image_limits():
    vmin, vmax = window.get_limits(data)
    norm = simple_norm(data, "sqrt", percent=99.0, clip=True)
print(vmin, vmax, calls)
thumbnail = norm(data[::8, ::8])
```

For an existing file use `python -m rastropy --scope image-limits
--audit script.py`. Fetch methods inside the scope. Existing bound
references continue to call their original functions. The scope is
synchronous and opt-in. A call to `use_backend("astropy")` or setting
`RASTROPY_DISABLE_ACCELERATION=1` disables native dispatch.

## ZScale display limits

```python
from astropy.visualization import ZScaleInterval
import rastropy as rt

z = ZScaleInterval(contrast=0.25)
stock = z.get_limits(data)
with rt.capture_dispatch() as calls, rt.accelerate_image_limits():
    fast = z.get_limits(data)
print(stock, fast, calls)
```

Astropy filters the full image, copies valid pixels and by default selects
up to 1,000 of them for a fit. [Rust](../rust/src/zscale.rs) goes straight
to those positions on unmasked integer images. With a mask or floating
pixels, Rust counts valid pixels in blocks to find the same positions in
the filtered sequence. Astropy still sorts, fits the slope, rejects outliers
and returns the two limits. Each call reads the current image.

Use C-contiguous arrays with 65,536 to 1,073,741,824 pixels. Eligible
formats are 8, 16, 32 and 64-bit integers of either sign and 32 and 64-bit
floats in either byte order. NumPy and Astropy masked arrays can carry a
matching contiguous boolean mask. A sample count of 1 through 65,536
is eligible. Smaller images, quantities, transposed views, custom subclasses
and unsupported settings go through Astropy. See the [precise conditions,
arguments and open parity questions](benchmarks/development375/PROOF.md).

For a [contact sheet](scripts.md#zscale-contact-sheets), choose a shared
range to compare detector counts across related exposures. Separate
ranges bring out detail in each frame and change the meaning of the same
gray level between frames.

On [six Palomar exposures](benchmarks/development375/README.md) the
shared fit sped up 26.11×. The complete job including reads and PNG
output sped up 1.68× using both scopes. See the [NumPy slicing control
and masked Hubble image](benchmarks/development375/README.md#does-a-numpy-slice-work-too)
before changing an existing custom sampler.

## Apply the stretch and palette

The separate `accelerate_image_rendering()` scope accelerates eligible
`ImageNormalize` and Matplotlib colormap calls after the limits are set.
The [Palomar example](scripts.md#rendering-a-fits-image) combines it
with FITS reading and this percentile scope. See [three sizes and a
Photutils comparison](benchmarks/development354/README.md) and the
[version and array restrictions](benchmarks/development354/PROOF.md).

## Try the detector example

From a checkout with a Python 3.12 release build, install the optional
rendering dependencies with uv. Substitute your own uncompressed FITS
primary images of matching dimensions. Use a new output filename.

```bash
uv sync --locked --python 3.12 --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
uv run --no-sync --locked --with matplotlib==3.11.2 --with pillow==13.0.0 \
    python -m rastropy --scope fits --scope image-limits --audit \
    examples/ccd_previews.py sheet.png science1.fits science2.fits
```

The [example](../examples/ccd_previews.py) derives limits from each full
detector before subsampling for display. The pixel at image coordinates
(0, 0) occupies the bottom left of its tile. Set `--step 1` for full
resolution. For the [Palomar data](https://doi.org/10.5281/zenodo.3254683)
use `--overscan 32` for a diagnostic row correction. Use this option
only if those rightmost columns are overscan for the selected frames.
It subtracts the per-row median and removes the specified columns.
These previews use a different stretch range for each exposure. Their
brightness levels are unsuitable for comparing source fluxes.

## What runs in Rust

The following limits apply to `PercentileInterval` and
`AsymmetricPercentileInterval`. See [ZScale](#zscale-display-limits)
for its separate input rules.

The qualified profile is Linux x86-64 with Astropy 7.2.4 and NumPy
2.4.6 or 2.5.5. Use contiguous ordinary ndarrays of 65,536 through
268,435,456 pixels, with unsigned 8-bit, signed or unsigned 16-bit,
or 32/64-bit floating-point values. Either byte order is supported.
The selector ignores nonfinite floats and reads the current pixels
on every call. Masks, quantities, sampled intervals, negative floating
zero, arrays with no finite pixels and unsupported types or layouts
return to the reference. Sampling retains NumPy's random state
transitions. Memory-mapped FITS arrays are eligible when Astropy
returns an ordinary contiguous ndarray backed by a map.

See [parity assumptions](benchmarks/development296/PROOF.md),
the [measurement protocol](benchmarks/development296/METHOD.md)
and [full timings](benchmarks/development296/REPORT.md).
