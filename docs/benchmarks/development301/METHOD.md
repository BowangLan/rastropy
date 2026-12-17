# Protocol for Gaussian integration on observed fields and spectra

## Workloads

Use the [Photutils M67 field](https://docs.astropy.org/projects/photutils/en/stable/api/photutils.datasets.load_star_image.html).
The [pinned plate](https://github.com/astropy/photutils-datasets/blob/8c97b4fa3a6c9e6ea072faeed2d49a20585658ba/data/M6707HH.fits)
comes from the National Geographic Society–Palomar Observatory Sky
Survey, digitized by STScI as part of the Digitized Sky Survey.

* **Artificial stars.** Read all 1,059 × 1,059 pixels, convert to binary64,
  generate a table of elliptical sources, render with
  [Photutils make_model_image](https://docs.astropy.org/projects/photutils/en/stable/api/photutils.datasets.make_model_image.html),
  add the generated image, and perform exact circular aperture photometry
  before and after injection. Return both measurements, their difference,
  flags, aperture areas, the input and both generated arrays. The
  [example](../../../examples/m67_artificial_stars.py) uses a seeded
  permutation of an 8 × 8 grid with subpixel jitter. The 4, 16 and 64
  source cases use nested prefixes of this same list. The 9 × 9 stamps
  neither touch one another nor clip the edge. Each source requires
  at least 81 × 21 × 21 scalar evaluations with original integrated
  sampling. Only the sky background is observed. Widths, amplitudes,
  orientation and positions are synthetic. This measures an aperture
  increment at known positions. Detection, completeness calibration,
  photon noise and physical flux inference are outside the task.
  [Hu et al.](https://arxiv.org/abs/1011.3892) provide context for
  artificial-star tests. This experiment does not reproduce that study.
* **Image filtering.** Read the same plate. Construct a 9 × 9 Gaussian
  with a FWHM of 2.5 pixels using Photutils `make_2dgaussian_kernel`.
  Convolve the complete image with Astropy using extended boundaries.
* **Spectrum filtering.** Read the 3,827 coadded flux samples in
  [SDSS 1323-52797-0012](https://dr20.sdss.org/sas/dr20/spectro/sdss/redux/26/spectra/1323/spec-1323-52797-0012.fits),
  the input from the [Specutils guide study](../development268/README.md).
  Construct a one-dimensional Gaussian with a standard deviation of
  two pixels and convolve with the same boundary setting. This is a
  smoothing benchmark without uncertainty propagation.

The target in every case is Astropy's `integrate` operation. The default
center-sampled images and the factor-ten oversampled images are separate
algorithms. Time each and report the number of changed output measurements
and the maximum and mean absolute differences from the integrated stock
values. For injection use the differential aperture sums. For smoothing
use every output pixel. Each method has its own equality comparison.

## Controls and decision

Use one fresh interpreter per workload and a release wheel from the same
Git revision. Pin one logical CPU and one numerical library thread.
Use the [existing Photutils environment](../development266/consumer/uv.lock).
A single process avoids mixing machines within a comparison. The file,
interpreter and library caches are warm during scored rounds. Startup,
imports, initial source checks, input verification, collection of garbage
before each call and observation checks after it are outside the clock.
Scope entry, every application call, FITS reads and scope restoration
are included. Report wall and process CPU time. Peak RSS is cumulative
through validation and timing for the whole job.

First run stock, repeat stock, scoped integration, both ordinary alternatives
and both alternatives with the scope enabled. Discard all seven times
from scoring. Require one Rust call per Gaussian on the integrated scoped
visit and zero calls on the other six visits. Check function restoration,
output bytes, dtypes, shapes, strides, flags, finite counts, column order
and warning absence. Each visit must match the first stock observation for
its algorithm. Abort on any mismatch. Do not enable tracing on timed calls.

For each of two blocks shuffle all six permutations of stock, control and
current with Python seed 3012026. Append both cheaper methods in shuffled
order after each triple. This gives 12 scored rounds. Compare wall times
using medians of within-round ratios. Resample complete rounds 10,000
times with NumPy's default generator seeded with 3012026. Use percentiles
2.5 and 97.5. Require the entire stock / repeat stock interval inside
0.95–1.05 for a speed claim. Require a paired median above 1.05 and lower
bound above one for a gain, below 1/1.05 with upper bound below one for
a regression. Require a lower bound at least 100 for a 100× claim.
Intervals assume exchangeable rounds on one runner. Cross-host,
cold-process and population inferences remain open.

These new uses of Photutils and SDSS do not replace the selected aperture
guide or Specutils quickstart. They add zero votes to the original ten
projects, even if an integrated operation exceeds 100×.
