# FITS sampling in a celestial mosaic

## Question

Does moving Reproject's image sampling into Rust save time in a complete
[2MASS mosaicking guide](https://github.com/astropy/reproject/blob/642008f8454b7dc93a494b07650ea571b086d18a/docs/mosaicking.rst#L17-L305)
when the coordinate transformations are already accelerated? Measure
the full guide and separate component costs. Count the eight-tile guide
once in the [project selection](../../workflow-mix.md).

## Data and observations

Use the [same input hashes](../development269/inputs.json), [science
observer](../../../benchmarks/m17.py), locked dependencies and
[workload boundaries](../development290/METHOD.md) as the preceding
mapping study. Prepare and check the original compressed FITS files,
guide and recorded service responses before the experiment. Cache
network inputs locally. A fresh interpreter executes each arm in
each round. Exclude interpreter startup, initial imports and cache
preparation. Include scope construction and teardown, data reading,
WCS projections, interpolation, coaddition and the guide's plots.
Use two coadds for the two smaller cuts and three coadds and three
rendered files in the complete original selection.

| Size | Exposures | Mosaic shape | Positions across all full grids | Image samples in mosaic |
|---|---:|---|---:|---:|
| Medium | 2 | 1,995 × 514 | 2,050,860 | 4 calls |
| Large | 4 | 2,201 × 943 | 8,302,172 | 8 calls |
| Super | 8 | 2,201 × 1,800 | 31,694,400 | 24 calls |

Require the historical stock observations on every visit. Compare
arrays, footprints, headers, selected statement observations, warnings,
service requests and rendered files as captured by the original observer.
The mosaic uses cropped detector footprints. The two diagnostics below
use the complete output field for each exposure, including positions
off the detector. Their times cannot be added to the mosaic time.

For those diagnostics the coordinator builds one full-resolution grid
per exposure with unmodified Astropy. Check the interleaved pixel pair
digest against the [archived detector observations](../development290/README.md),
store the row and column planes in Reproject order and read them in
each worker. Time one nearest-neighbor and one bilinear call to the
actual interpolation binding per detector, in that order, with the
original big-endian float32 image and a preallocated binary64 output.
Sum calls separately by interpolation order. Exclude reading and
allocation of the inputs and output, scope setup, checks and hashing
from these two clocks. Require every output element to be written,
including the original NaN bits, the returned object to be the supplied
output, identical full output hashes, unchanged image and coordinates,
and no warnings. The diagnostics use no stored science results.

## Comparisons and decisions

Run each size on a separate Linux host, using the same two to four
eligible logical CPUs across configurations and one thread each for
BLAS, OpenMP, NumExpr and Rayon. Require Python 3.12.16. Record versions,
CPU model, dependency and source digests, wall time, CPU time, and
cumulative peak resident memory per process.

* Stock and control use unmodified Astropy and Reproject. Neither
  process imports Rastropy.
* Mapping uses `accelerate_pixel_mappings(reproject=True, max_bytes=256 * 2**20, interpolate=False)`.
* Sample enables interpolation in that same release wheel. All eligible
  sampler calls must dispatch to Rust. Both accelerated configurations
  must perform one projection per detector, reuse the checked mappings
  on subsequent passes, and restore their bindings and clear the cache.
  No substitution of saved image values is allowed.

Use one unscored round followed by two blocks of four rounds with the
[balanced ordering](../development275/schedule.py) and seed 2752026.
Keep partial results from a failed job and exclude that job from
performance claims. Report medians of within-round elapsed ratios
and 95% percentile intervals from 10,000 whole-round bootstrap samples
with seed 2852026. A stock/control interval extending outside
[0.95, 1.05] invalidates a speed decision for that row. A gain requires
a median above 1.05 and a lower bound above 1. A regression requires
a median below 0.95 and an upper bound below 1. A 100× qualification
requires a lower bound of at least 100. Other results are inconclusive.
The intervals assume exchangeable rounds within each job. They do
not quantify variation between machines.
