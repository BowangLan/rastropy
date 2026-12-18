# From a FITS header to a verified CCD file

[Measured times](REPORT.md) · [Method and inputs](METHOD.md) ·
[Parity contract](../development339/PROOF.md) ·
[Download interactive charts](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development339/compare.html)

For 14 Palomar frames, copying the headers took **0.983 ms with Astropy**
and **0.326 ms with Rastropy**. The same change saved about 1.1 ms
during export to 14 in-memory HDU lists. A complete file round trip
spent hundreds of milliseconds reading and verifying the images.

Use a previously loaded Astropy CCDData object with a FITS Header.

```python
import rastropy as rt

original = ccd.header.copy()
with rt.accelerate_fits_header_copies():
    accelerated = ccd.header.copy()

original_hdus = ccd.to_hdu()
with rt.accelerate_fits_header_copies():
    accelerated_hdus = ccd.to_hdu()
```

## Copy just the headers

<picture>
  <source media="(max-width: 640px)" srcset="copy-mobile.svg">
  <img src="copy.svg" alt="Header.copy has a noisy single-frame repeat. Six frames run 3.70× as fast and fourteen frames run 3.05× as fast.">
</picture>

Each call makes independent cards and rebuilds the lists of positions for
duplicate keywords. Pixels stay untouched. The repeat interval for a
single frame exceeded the 5% tolerance, so that row has no speed claim.

## Build an HDU list

<picture>
  <source media="(max-width: 640px)" srcset="hdu-mobile.svg">
  <img src="hdu.svg" alt="CCDData.to_hdu runs 1.20×, 1.24× and 1.20× as fast on one, six and fourteen frames.">
</picture>

Only the copy method changes here. Astropy still builds the HDUs and
retains the reference to the science pixels.

## Read, write to memory and verify

<picture>
  <source media="(max-width: 640px)" srcset="pipeline-mobile.svg">
  <img src="pipeline.svg" alt="The verified FITS round trip runs 1.23×, 1.38× and 1.37× as fast on one, six and fourteen frames.">
</picture>

The green **Prior** bar uses `accelerate_fits()` for reading and writing
the images, including scaling and checksums. Red adds the header copy
scope. For 120,207,360 pixels, the paired ratio of prior to current was
1.000 with a 95% interval of 0.973 to 1.017. The file-level gain over
stock is already present with the earlier FITS scope.

Each row compares elapsed time per list in 12 paired rounds on one CPU.
The three sizes used separate hosts. Bars show medians and the speedup
uses paired ratios. Read the panels independently. The last two include
header copies. The release, per-round clocks, warning records and output
digests are linked in the [report](REPORT.md). The
[common verifier](../development339/verify.py) checks all three sizes.
