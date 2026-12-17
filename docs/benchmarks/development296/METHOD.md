# Measuring display limits on detector images

## Workloads

* **Guide.** Use all 35 source blocks of the selected
  [Photutils aperture guide](https://github.com/astropy/photutils/blob/08f0104dacaf205a85692ec64367ff4b861e9981/docs/user_guide/aperture.rst#L1004).
  Use the same controlled clock, two generated datasets, original
  plot, four file renders and 28 observations as the [earlier
  study](../development266/README.md). Include generation, photometry,
  table formatting, plots and observation collection. Exclude reading,
  compilation and imports for setup. Use the [hosted job](../../../.github/workflows/display-limits.yml)
  for the project ledger. Also run it on the detector benchmark host
  and publish that replica separately, regardless of its result. Keep
  the original 0.1 project weight. No other task here receives a vote.
* **Detector previews.** The [Palomar observations](https://doi.org/10.5281/zenodo.3254683)
  come from chip 0 of the Large Format Camera, also used in the
  [Astropy CCD reduction guide](https://www.astropy.org/ccd-reduction-and-photometry-guide/notebooks/06-03-science-images-calibration-examples.html).
  Credit Erik Tollerud and Matthew Craig (2019), CC BY 4.0.
  Medium uses VV124 exposure 043, large uses the six flat fields
  and two science exposures, and super uses [all 24 files](frames.json)
  in path order, including the bias and dark frames. Each has
  4,128 × 2,080 pixels. Read with Astropy, derive 99% display limits
  on the complete image, apply a square-root stretch with clipping to
  every eighth row and column, round to eight bits and save a PNG
  contact sheet. The [example](../../../examples/ccd_previews.py)
  shows the exact file layout. A nested clock measures only the
  construction of the [normalization](https://docs.astropy.org/en/stable/visualization/normalization.html),
  summed over frames.
* **Row correction.** Use the same eight large exposures. Subtract
  the median of the rightmost 32 columns per row and remove those
  columns before computing the display limits on binary32 pixels.
  This is a diagnostic preview. It does not calibrate the detector.
* **Full resolution.** Run Astropy's original `fits2bitmap` on
  exposure 043 with a square-root stretch and 99% interval. Include
  file reading, normalization, colormapping and saving all 8,586,240
  pixels as PNG. Use the original logging and return status.

## Controls and gates

Pin the [consumer environment](../development266/consumer/uv.lock),
the release wheel, one logical CPU and single-threaded numerical
libraries. Keep the same imports across all four configurations.
Stock and control run the unchanged methods. Previous uses ordered
Gaussian stamps for the guide, or the FITS scope for detector files.
Current adds the display interval scope to previous. Time scope entry
and exit. Exclude setup, downloads, file verification, garbage collection
before each visit and validation of the returned outputs. File reads
use a warmed filesystem. Shared machines can still vary in load.

Run each configuration first in its own fresh process for comparison
of dispatch counts, restoration and process peak RSS through the end
of the operation. Include imports and data checks in RSS. Require exact
output equality including PNG bytes, decoded pixels, shape, mode,
both limits of every preview, or all 28 guide fields. Require no captured
warnings. Any missing input, changed observation or failed gate stops
the respective job. No timing outliers are dropped.

Run one warm-up round in the timing process. Then use the [fixed
scheduler](../development275/schedule.py) with five balanced blocks for
the guide and three for each detector workload. Each configuration
occupies each position once per block. Compare wall times paired
within 20 guide rounds or 12 detector rounds. Record process CPU as a
secondary check. Report medians of paired ratios and percentile 95%
intervals across 10,000 bootstrap resamples of complete rounds using
seed 2962026. The stock/control interval must lie inside [0.95, 1.05]
or the comparison is inconclusive. Require a median above 1.05 and a
lower endpoint above 1 for a gain, or a median below 1/1.05 and an
upper endpoint below 1 for a loss. Require a lower endpoint of at least
100 to qualify at 100×. The inner clock has its own controls. These
intervals assume exchangeable rounds and exclude hardware uncertainty.
