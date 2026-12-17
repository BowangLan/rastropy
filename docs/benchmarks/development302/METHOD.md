# TESS centroid and cutout protocol

## Inputs and scientific scope

Use ten consecutive [TESS calibrated full-frame images](https://archive.stsci.edu/missions-and-data/tess/data-products.html)
from sector 1, camera 4, CCD 3 on day 206 of 2018. The [MAST public
S3 archive](https://archive.stsci.edu/tess/bulk_downloads.html) supplies the
[files in time order](inputs.sha256). Each file is identified by its
SHA-256 hash. Use extension 1, rows 0 through 2047 and columns 44 through
2091, indexed from zero. Convert to native binary64 and subtract the
median of that exposure. Require finite pixels and zero DQUALITY.
Record TSTART and TSTOP as supplied. No data files are included in Git.

In the first exposure take all pixels equal to their 5 × 5 local maximum
and above five times 1.4826 times the median absolute residual. Use the
default SciPy reflected edge rule. Keep ties and detector row order.
The 54,268 resulting positions are candidate peaks. Neighbors, blends,
cosmic rays and residual background can bias a center of mass. This
example makes no source identification or astrometric accuracy claim.

[Photutils centroid_sources](https://docs.astropy.org/projects/photutils/en/stable/api/photutils.centroids.centroid_sources.html)
uses a local window and defaults to `centroid_com`. Use a 7 × 7 box,
clipped at detector edges. Treat the first positions as fixed for all ten
frames. Output positions refer to the cropped detector with x first.
Retain the individual times, initial peak coordinates and every centroid.
The [example](../../../examples/tess_centroids.py) imports the original
library. The [Astropy helper](https://docs.astropy.org/en/stable/api/astropy.nddata.overlap_slices.html)
uses array-axis order. The [Cutout2D](https://docs.astropy.org/en/stable/api/astropy.nddata.Cutout2D.html)
position argument instead uses x first.

## Timed regions

* **Medium, large, super** use 1,024, 16,384 and 54,268 positions from
  the same first image. Select evenly spaced integer indices with
  `np.linspace` including both endpoints. Start with a prepared image
  and two contiguous coordinate vectors. Time one public Photutils call
  and return both views. A separate [NumPy method](independent.py)
  groups clipped shapes, gathers up to 4,096 stamps at a time and
  computes their moments. This is an independent comparison for this
  specific integer catalog. It does not implement the public API.
* **Exposure and series** use one and ten images. Time the entire
  [tracking function](../../../examples/tess_centroids.py) including
  FITS reading, background estimation, candidate selection on the
  first exposure, centroid calls and packing the results. This gives
  54,268 and 542,680 position measurements, respectively. Output file
  serialization and printing are optional and outside the clock.
* **Astropy and Photutils** each extract 8,192 stamps from the prepared
  first image using `Cutout2D` and `CutoutImage` respectively. Use evenly
  spaced indices, partial mode, zero fill and default copy settings.
  Include the loop, object construction, recording both sets of slices
  and summing each stamp. No input WCS is attached.

All calls use a warm interpreter on one logical CPU with thread pools
set to one. Include acceleration scope entry and exit where used.
Imports, input hashes, setup of prepared data, dispatch capture, garbage
collection before the call and output checks are outside scored clocks.
Peak RSS is cumulative over each whole job. Jobs can run on different
machines. No comparison of absolute timings between jobs demonstrates
scaling on one processor.

## Protocol and decisions

Pin dependencies and build a release wheel with uv and Maturin. The
[driver](run.py) performs an unscored stock, repeat stock and scoped run
and an additional array comparison on the three prepared centroid tasks.
Count native calls only during this round. Require one batched call per
exposure or two interval calls per cutout, as applicable. Require no
other dispatch. All visits must match the original numerical hashes,
layout and observed ownership. Verify hook restoration, no warnings
and unchanged inputs, code, extension and host. Local preflight
observations select the design and check the inputs. They are excluded
from scored evidence.

For each task run all six orders of stock, control (repeat stock) and
current twice, shuffling each block with seed 3022026. Where applicable
append the NumPy comparison to each round, so the NumPy contrast can
have order bias. Use median paired wall ratios. Report 95% percentile
intervals from 10,000 resamples of whole rounds, with the same seed
and NumPy's default generator. Check that the stock/control interval
is contained in [0.95, 1.05]. If it fails, label the job unstable and
make no speed claim. Otherwise a gain needs a median above 1.05 and
a lower bound above 1. A regression needs a median below 1/1.05 and
an upper bound below 1. Require the lower bound to reach 100 for a
100× qualification. The interval assumes exchangeable rounds within
one job. These overlapping cases contribute zero additional votes
to the [ten-project study](../../workflow-mix.md). The selected
Photutils guide measures aperture photometry, a different task.
