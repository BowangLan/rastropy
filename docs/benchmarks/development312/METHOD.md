# Solar spectroscopy protocol

Use the [IAG solar flux atlas](https://www.astro.physik.uni-goettingen.de/research/flux_atlas/)
from [Reiners et al. (2016)](https://ui.adsabs.harvard.edu/abs/2016A%26A...587A..65R/abstract).
Verify the [visible-band file](https://www.astro.physik.uni-goettingen.de/research/flux_atlas/solar_atlas_V1_405-1065)
by size and SHA-256 against the [earlier spectroscopy study](../../../benchmarks/spectroscopy.py).
Extract its first two columns, wavenumber in inverse centimeters and
normalized flux, into a checked NumPy file. Map it read-only. Use contiguous
cuts of 32,768 and 262,144 rows centered on the minimum flux in the
15,220–15,255 band, then all 4,057,462 rows. They overlap.

The [Specutils examples](https://docs.astropy.org/projects/specutils/en/stable/fitting.html)
use Astropy Gaussian models for spectral features. Here we exercise the
[Astropy model](https://github.com/astropy/astropy/blob/v7.2.4/astropy/modeling/functional_models.py)
and fitter directly. This is a separate benchmark with zero additional
weight in the [ten-project comparison](../../workflow-mix.md).

## Four outcomes

* **Primary** — screen for absorption features in disjoint windows of 8,192
  samples. Merge any short remainder into the last window. Select the deepest
  point in the middle three quarters of each window and subtract its wavenumber
  from the window coordinates. Fit the full window of one minus normalized flux
  with `TRFLSQFitter` and a single `Gaussian1D`. Initialize the amplitude to
  the depth floored at 0.01, mean to zero and width to 0.2. Bound the parameters
  to [0, 2], [−1, 1] and [0.01, 1.5]. Keep the original solver, an 80-evaluation
  limit, warnings and failures. Return fitted parameters, residuals and complete
  optimizer diagnostics for every window. Blends, continuum structure and
  parameter limits can make a single Gaussian a poor fit. No line identification
  or physical parameter estimate is implied.
* **Profile** — call a prepared Gaussian model over every wavenumber, centered on
  the selected minimum, with its measured absorption depth and width 0.2.
* **Derivatives** — call `fit_deriv` for that profile, returning all three arrays.
* **Broad profile** — repeat the model call with a width of one quarter of the
  wavenumber span. This control keeps every point inside the evaluated interval.

Time a batch of 128, 16 or 2 calls for each prepared operation, respectively,
and one complete fit survey per input size. The scope enters and exits once
inside each clock. Time spent selecting peaks, constructing models, fitting
and computing residuals is included in the survey. Exclude process startup,
imports, data download and preparation, validation and result hashing.
Peak RSS includes setup and checks across all four tasks in the worker.

## Measurement and decision

Run the [driver](run.py) against a release wheel, with one logical CPU and
one numerical thread. Use three new interpreters per round. Stock and
repeat stock never import Rastropy. Current enables `accelerate_gaussians`.
Start with one unscored round that traces current dispatch. Run two blocks
containing each permutation of the three arms once in shuffled order with
seed 3122026. Verify all selected result bytes, layout, types, warning
categories and messages, solver fields, input digests, dispatch counts,
CPU affinity and binding restoration against the initial stock visit.
For a batch of repeated identical calls, observe the final output and count
every dispatch. Abort on any discrepancy. Retain incomplete runs separately.
Do not replace individual observations.

Use the median of the 12 within-round ratios for each comparison.
Resample whole rounds 10,000 times with NumPy default_rng seed 3122026
and report the 2.5th and 97.5th percentiles of the bootstrap medians.
Require the stock / repeat interval inside [0.95, 1.05] for any verdict.
A gain requires a median above 1.05 and a lower limit above 1.
A regression requires a median below 1/1.05 and an upper limit below 1.
Otherwise classify the result as inconclusive. The 100× threshold requires
a lower limit of at least 100. Compare only within each job. These intervals
describe sampling variation on that host without a multiple-testing adjustment.
