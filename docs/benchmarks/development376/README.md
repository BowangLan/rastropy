# How fast is reading unsigned FITS images?

Reading the **15 JWST quality arrays** took **22.48 ms with Astropy**
and **3.64 ms with Rastropy**. Counting the bad pixels as well took
23.11 ms and 4.17 ms. Both counts found **18,246** pixels with the
[`DO_NOT_USE` flag](https://jwst-pipeline.readthedocs.io/en/stable/jwst/references_general/references_general.html),
including pixels with other flags set.

[Download the interactive charts](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development376/compare.html)
and open the saved HTML locally. Switch between tasks and runs, compare
all four methods, show the repeat workers or see the time saved. Open
each example to see the code for both sides.

<picture>
  <source media="(max-width: 640px)" srcset="overview-mobile.svg">
  <img src="overview.svg" alt="JWST quality flags ran 6.17× as fast, all five planes 11.21× and Palomar image checks 1.26×. The M13 sum and save failed the timing repeat check.">
</picture>

Compare bar lengths **within a row**. Shorter means less elapsed time.
Each row uses its own scale. A dash means the repeat check failed.
These time charts show the [original hosted run](REPORT.md).
[Check the same tasks on a fresh runner](CONFIRMATION.md) or inspect
the [shared development machine](SECOND.md) separately.

## What changes in Python?

```python
import numpy as np
import rastropy as rt
from astropy.io import fits

# In these NIRSpec files extension 3 is DQ.
original = [fits.getdata(p, ext=3) for p in paths]

with rt.accelerate_fits_getdata(unsigned=True):
    accelerated = [fits.getdata(p, ext=3) for p in paths]

for a, b in zip(original, accelerated, strict=True):
    np.testing.assert_array_equal(a, b, strict=True)
```

[Astropy](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/hdu/image.py#L781-L829)
reads signed storage, converts to an unsigned type and subtracts
the offset using unsigned arithmetic. For the supported offsets
[Rust](../../../rust/src/fits_image.rs) flips one bit and reverses
the bytes in each word. The result has its own writable storage.
Disabling mapping allows reuse of the private read buffer. Explicit
`memmap=True` on scaled images still raises Astropy’s error.
[See the exact conditions](PROOF.md).

## JWST NIRSpec

<picture>
  <source media="(max-width: 640px)" srcset="jwst-mobile.svg">
  <img src="jwst.svg" alt="Read 15 DQ arrays 6.17×, disable mapping 6.29×, include headers 5.79×, count flagged pixels 5.54×, request all five planes 11.21×.">
</picture>

The last row keeps **75 separate calls** in both versions. It reads
SCI, ERR, DQ and two variance planes in order. Rust locates each
plane, decodes 15 DQ arrays and lets Astropy map the other 60.
Those 60 can defer pixel access. This explains why a bigger speedup
here says little about processing every pixel. If you control the
read loop, also [compare opening each file once](../development374/README.md).

## Five M13 exposures

<picture>
  <source media="(max-width: 640px)" srcset="m13-mobile.svg">
  <img src="m13.svg" alt="Read five primary images 1.61×, disable mapping 1.56×, include headers 1.56×. Sum and save timings were unstable.">
</picture>

The five blue frames come from [Learn Astropy](https://learn.astropy.org/tutorials/FITS-images.html).
The last row adds the images in order into a double-precision array
and writes a new FITS file. All 11,586,240 output bytes agreed with
the independent reference. We withhold the hosted speedup for this
operation because the unsigned reader’s two workers disagreed.
[Run the script and compare the files](../../scripts.md#sum-unsigned-ccd-images).

## Palomar CCD images

<picture>
  <source media="(max-width: 640px)" srcset="bias-mobile.svg">
  <img src="bias.svg" alt="Read one VV124 science frame 1.50×, read six biases 1.40×, read six with mapping off 1.41×, average and write the biases 1.17×.">
</picture>

Reading six bias images saved about 12 ms. The same saving matters
less when the job also averages 51.5 million input pixels and writes
a 68,693,760-byte FITS file. The mean includes no clipping or overscan
removal.

<picture>
  <source media="(max-width: 640px)" srcset="night-mobile.svg">
  <img src="night.svg" alt="Across 24 CCD images, reading ran 1.43× as fast, reading with mapping off 1.42× and computing image levels 1.26×.">
</picture>

The last row reads and inspects **206,069,760 pixels**, one frame
at a time. It reports the minimum, maximum and mean of each image.
These [24 chip-zero frames](../development296/frames.json) were
provided by [Tollerud and Craig, 2019](https://doi.org/10.5281/zenodo.3254683)
under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## Which Rastropy block should I use?

Use `accelerate_fits_getdata(unsigned=True)` when reading these
unsigned images. The general `accelerate_fits()` block keeps
Astropy’s HDU objects and speeds up card parsing and scaling.
The bars below compare the two **Rastropy** approaches directly.

<picture>
  <source media="(max-width: 640px)" srcset="prior-mobile.svg">
  <img src="prior.svg" alt="Compared with the general FITS block, unsigned getdata improved DQ reads 5.23×, flag counts 4.72×, all five planes 9.28×, bias reads 1.11× and detector checks 1.08×. No reliable M13 export ratio.">
</picture>

The default `accelerate_fits_getdata()` handles plain images
and sends scaled ones back to Astropy. That extra check can cost
time when all the requested images need unsigned decoding. For
all five JWST planes it already handles 60 of the 75 requests
directly. Enabling the option then reduces **31.30 ms to 8.81 ms**.

<picture>
  <source media="(max-width: 640px)" srcset="plain-mobile.svg">
  <img src="plain.svg" alt="Against default getdata, unsigned decoding improved DQ reads 6.83×, reads with mapping off 7.00×, five planes 3.56×, M13 reads 1.72×, six biases 1.45× and 24 exposures 1.47×.">
</picture>

## How reliable are these comparisons?

**15 of 16 tasks** ran faster than Astropy on both hosted runners.
The first runner used AMD EPYC, the [repeat](REPEAT.md) used Intel
Xeon. On JWST quality arrays, the speedup was 6.17× and 6.34×.
For six Palomar biases it was 1.40× and 1.73×. The same code and
input can give different savings across machines.

<picture>
  <source media="(max-width: 640px)" srcset="confirmation-mobile.svg">
  <img src="confirmation.svg" alt="Time saved on two hosted runs. Fifteen gains repeated including 11.21× and 11.78× for five JWST planes. The M13 export was unavailable on the first run.">
</picture>

Here **longer bars mean more time saved**. The upper bar shows the
original run and the lower bar the repeat. The M13 export ran 1.19×
as fast on Intel. We left its original speedup blank after a failed
timing check, so it remains unavailable in the [joint comparison](CONFIRMATION.md).
None cleared 100×. These are related operations on 44 files. They
contribute no additional projects to the [ten-project comparison](../../workflow-timings.md).

On the [shared development machine](SECOND.md) **one of 16** comparisons
passed both repeat checks. With mapping off, reading five M13 images
took 21.85 ms with Astropy and 12.19 ms with Rastropy (1.79×).
We show the times for the other 15 and withhold the ratios. The files
and outputs matched across all three runs. The [repeat plan](REPLICATION.md)
specified the two hosted measurements for the joint comparison.

Each task uses 48 balanced rounds with two separate processes per
method. Ratios are medians of paired elapsed times. They can differ
from ratios of displayed medians. Every timed result was checked
against [the byte-level reference](reference.json) outside the
timer. A timing check and an output check answer different questions.

[Hosted times, intervals and memory](REPORT.md) ·
[Hosted repeat](REPEAT.md) · [Which gains repeated?](CONFIRMATION.md) ·
[Second machine](SECOND.md) · [Measurements and sources](METHOD.md) ·
[Proof and remaining gaps](PROOF.md) ·
[Run the detector examples](../../../examples/unsigned_fits.py)

From the repository root with a full Git history, check the records,
regenerate the reports and test the interactive chart with Node.js.

```bash
uv sync --locked --python 3.12
study=docs/benchmarks/development376
export PYTHONPATH="$PWD/src:$PWD"
uv run --locked --no-sync python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/analysis.py" --second | cmp - "$study/SECOND.md"
uv run --locked --no-sync python -B "$study/analysis.py" --repeat | cmp - "$study/REPEAT.md"
uv run --locked --no-sync python -B "$study/confirmation.py" --check
uv run --locked --no-sync python -B "$study/charts.py" --check
node "$study/check_chart.mjs"
```
