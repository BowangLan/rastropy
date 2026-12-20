# Reading FITS images with Astropy and Rastropy

Writing a cube of ten TESS cutouts took **9.49 ms with Astropy** and
**2.96 ms with Rastropy**. Most of each frame stayed on disk or in the
operating system's cache. Copying every science pixel gave a smaller gain.

<picture>
  <source media="(max-width: 640px)" srcset="overview-mobile.svg">
  <img src="overview.svg" alt="Ten TESS files. Map the science images in 7.821 ms with Astropy or 1.140 ms with the Rastropy image scope, 6.88×. Copy all pixels in 63.68 vs 54.71 ms, 1.16×. Write a cutout cube in 9.491 vs 2.962 ms, 3.20×.">
</picture>

[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development373/compare.html)
· [Try two examples](../../scripts.md#read-a-local-fits-image)
· [Raw results, intervals and memory](REPORT.md)

Compare bars within each task. Blue is stock Astropy. Purple adds the
general FITS scope. Red selects the image scope. Shorter bars are faster.
A ratio below 1 means the second method took longer. Each ratio uses the
median of 48 paired observations. Separately rounded times can yield a
slightly different ratio.

## What changes in my script?

For the TESS files, use the first extension. With default memory
mapping all three versions can return before reading most pixels.

```python
from astropy.io import fits
import numpy as np
import rastropy as rt

original = [fits.getdata(p, ext=1) for p in paths]

with rt.accelerate_fits():
    general = [fits.getdata(p, ext=1) for p in paths]

with rt.accelerate_fits_getdata():
    direct = [fits.getdata(p, ext=1) for p in paths]

# Read every pixel to check the arrays after timing.
for a, b, c in zip(original, general, direct, strict=True):
    np.testing.assert_array_equal(a, b, strict=True)
    np.testing.assert_array_equal(a, c, strict=True)
```

| Approach | How it finds the array | Who reads the pixels? |
| --- | --- | --- |
| [Astropy](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/convenience.py#L130-L266) | Opens a list of header and data units (HDUs), selects the image and asks for its data | Astropy |
| [Rastropy · FITS](../../../src/rastropy/_fits_image.py) | Keeps the Astropy lookup, with Rust for splitting cards | Astropy, with Rust available for unsigned conversion |
| [Rastropy · image](../../../src/rastropy/_fits_getdata.py) | Uses [Rust](../../../rust/src/fits_getheader/info.rs) to get the file offset, dimensions and pixel type of a supported plane | The same Astropy array reader, with the same mapping or copy option |

For a full read, add `memmap=False` to every call. The ten TESS
files occupy 355.48 MB and their science arrays contain 177.54 MB of
pixels. The [cutout example](../../../examples/fits_image_reads.py) uses
just 40,960 pixels and produces a byte-identical 167,040-byte FITS cube.

## Which extension do you need?

On Hubble files with empty primaries, the default Astropy call returned
the two science images in **9.63 ms**. Explicitly selecting `ext=1`
returned them in **2.98 ms**. The image scope took **0.87 ms** and
**0.58 ms**, respectively. The first choice checks the entire HDU list.
The second can stop after the requested HDU. The chart compares like
arguments, so the 11.13× result applies only to the default call.

<picture>
  <source media="(max-width: 640px)" srcset="primary-mobile.svg">
  <img src="primary.svg" alt="Speed of the image scope relative to Astropy. Horsehead primary 3.31×. Hubble default 11.13×. Hubble first extension 5.13×. Both ACS/WFC detectors 6.24×.">
</picture>

The same pattern holds on 15 JWST NIRSpec exposures. Selecting the
first extension still gives **10.50×** with the image scope. Asking
for a fresh editable `Header` with every image changes the gain to
**7.49×**. These times end when the arrays and optional headers return.

<picture>
  <source media="(max-width: 640px)" srcset="missions-mobile.svg">
  <img src="missions.svg" alt="JWST mapping speedups for default, first extension, and returning image plus header were 14.18×, 10.50× and 7.49×. For TESS they were 8.65×, 6.88× and 4.23×.">
</picture>

## What happens when I use the pixels?

Counting Hubble quality flags visits every pixel in two planes. It
took 11.16 ms with Astropy and 7.72 ms with the image scope. All
approaches found 0 and 6,349 pixels with bit 256 set.

<picture>
  <source media="(max-width: 640px)" srcset="pixels-mobile.svg">
  <img src="pixels.svg" alt="Copy TESS images 1.16×, count Hubble flags 1.45×, and write TESS cutouts 3.20×. On M13 the general FITS scope wins. The image scope delegates and runs at 0.95× and 0.97×.">
</picture>

**For unsigned M13 images, use `rt.accelerate_fits()`.** It decoded
the five images in 8.27 ms versus 12.04 ms with Astropy and 12.65 ms
with the image scope. The image scope fell back on all five frames.
Its **0.949×** ratio qualified as a slowdown. Adding the frames and
writing the sum was **1.07×** as fast with the general scope. The
image scope's **0.968×** fell inside the study's 5% margin.

## Which Rastropy scope is faster?

Here purple is the baseline. Switch between the two scopes for the same
script, without changing its Astropy arguments.

<picture>
  <source media="(max-width: 640px)" srcset="scopes-mobile.svg">
  <img src="scopes.svg" alt="Relative to general FITS, the image scope was 8.78× as fast for JWST extension 1 and 3.36× for a TESS cutout cube. It ran at 0.65× on M13 decoding and 0.90× on M13 stacking.">
</picture>

## How strong is the evidence?

All 5,760 timed invocations matched [independently computed outputs](oracle.py).
They included 35,136 `fits.getdata` calls. All 45 pairwise comparisons
passed the repeat rule. Against stock Astropy the image scope had 13 gains,
one slowdown and one inconclusive result. None reached 100×. These are
related tasks on 33 warm local files on a single machine. They add no
vote to the [ten projects](../../workflow-timings.md). See the
[domain, mathematical checks and unresolved parity gaps](PROOF.md).


## Verify the results

[Measured revision](https://github.com/BowangLan/rastropy/commit/6f02c621f646d20d7920876dedd02d71e6ad3501)
· [Hosted job](https://github.com/BowangLan/rastropy/actions/runs/50621762339/job/156200798918)
· [Raw record hashes](pins.json)
· [Download and repeat the study](METHOD.md#reproduce)

From a checkout with the measured revision in Git history, use uv
and Node from the repository root. The saved results check requires
no data download. Omit `--git` to check the records without looking
up the measured commit in a shallow checkout.

```bash
uv sync --locked --python 3.12 --no-install-project
export PYTHONPATH="$PWD"
study=docs/benchmarks/development373
uv run --locked --no-sync python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
node "$study/check_chart.mjs"
```
