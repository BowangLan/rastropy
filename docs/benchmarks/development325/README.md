# Cosmic-ray removal on CCD images

[Timings and intervals](REPORT.md) · [Inputs and clocks](METHOD.md) ·
[Correctness and limitations](PROOF.md) · [Input contract](../../ccdproc-spatial.md#lacosmic)

The full CCDProc reduction guide took **90.47 ms with stock packages**
and **13.23 ms with Rastropy**, including both cosmic-ray methods and
all 31 statements. The paired speedup was **6.83×** (95% interval
6.78–6.88×). The [ten-project comparison](../../workflow-timings.md)
counts the guide once.

## Cleaning the Palomar image

Start with an Astropy CCDData frame in ADU. Keep CCDProc's gain, read
noise and threshold identical in both calls. These settings are the
ones used for this example exposure.

```python
import ccdproc
import numpy as np
import rastropy

original = ccdproc.cosmicray_lacosmic(ccd, sigclip=5, gain=1.1, readnoise=5.0)
with rastropy.accelerate_ccdproc() as run:
    accelerated = ccdproc.cosmicray_lacosmic(ccd, sigclip=5, gain=1.1, readnoise=5.0)

np.testing.assert_array_equal(original.mask, accelerated.mask, strict=True)
np.testing.assert_array_equal(original.data, accelerated.data, strict=True)
print(run.separable_medians)
```

<picture>
  <source media="(max-width: 640px)" srcset="palomar-mobile.svg">
  <img src="palomar.svg" alt="CCDProc cosmic-ray cleaning with accelerate_ccdproc compared to stock on Palomar regions of 512 by 544, 1,536 by 1,568 and 4,128 by 2,080 pixels. Speedups in that order were 7.96×, 7.97× and 5.63×.">
</picture>

All three images are overlapping regions of one observation. The largest
is the entire detector, including overscan. The clocks include entering
and leaving the scope. Reading FITS and building the input frame take
place before timing. All 17 filter calls ran in Rust for each accelerated
image. Every mask bit and cleaned pixel matched stock.

## What changed inside the detector?

Astro-SCRAPPY applies a median across each row and then down each column.
Rust keeps the horizontal results for only the rows in the current
window. It uses compare-exchange operations to find the median and copies
the original border pixels. Astro-SCRAPPY still identifies cosmic rays,
grows the mask and repairs flagged pixels.

<picture>
  <source media="(max-width: 640px)" srcset="median-mobile.svg">
  <img src="median.svg" alt="One internal 7-pixel median with accelerate_ccdproc compared to stock on Palomar regions of 512 by 544, 1,536 by 1,568 and 4,128 by 2,080 pixels. Speedups in that order were 15.67×, 47.26× and 37.77×.">
</picture>

This chart isolates a single 7-pixel filter in the detector. Its timing
includes the scope and uses a prepared float32 electron image. The filter
is already included in the cleaning operation. The two times overlap.
Compare bars within a row because each input size ran on a separate host.

## Isolating the new optimization

The same build with `accelerate_ccdproc(lacosmic=False)` took 22.30 ms
on the guide. Enabling the filters gave a further **1.68×** in those
same rounds. Both configurations also enabled
`accelerate_uncertainties()`. The [earlier study](../development313/README.md)
used another host. Use the simultaneous controls to compare versions.

## Reproduce the checks

In the [uv environment](../../../README.md#install-with-uv), run the
following from the repository root. The archived checks use saved
observations. The consumer tests use packages installed from the lock.

```sh
study=docs/benchmarks/development325
consumer=docs/benchmarks/development267/consumer
export PYTHONPATH="$PWD/src:$PWD"
uv run --locked --no-sync python -B "$study/verify.py"
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B -m scripts.ccd_charts --check
uv sync --locked --project "$consumer" --python 3.12.16
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
uv run --locked --no-sync --project "$consumer" python -B "$study/prove.py"
uv run --locked --no-sync --project "$consumer" --with pytest==9.2.0 python -m pytest -q tests/test_ccdproc_lacosmic.py
for arm in stock rust; do
  for package in ccdproc astroscrappy; do
    uv run --locked --no-sync --project "$consumer" --with pytest==9.2.0 python -B "$study/upstream.py" "$arm" "$package"
  done
done
```

Use `verify.py --git` in a full clone to verify the measured revision.
To run all four inputs locally, use the original guide and the extracted
Palomar FITS file from the [workflow](../../../.github/workflows/ccd-lacosmic.yml).
Replace the two filenames below with their local paths.

```sh
"$consumer/.venv/bin/python" -B "$study/replay.py" reduction_toolbox.rst ccd.043.0.fits > replay.json
```

The replay compares stock and current within that machine before writing
its observations. Different processors can produce different guide digests.
The [proof notes](PROOF.md) identify the observed differences.
