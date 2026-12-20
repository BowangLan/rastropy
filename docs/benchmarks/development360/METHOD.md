# Measuring celestial axes and detector sizes

Use the original public calls from Astropy and compare the same code inside
`rastropy.accelerate_wcs_axes()`. The [API contract](PROOF.md) names the
two native paths and the cases that stay in Astropy. The
[downstream survey](../development229/SURVEY.md) found WCS in eight
projects, the area utility in four and the scale utility in two.
These jobs add no votes to the ten-project comparison.

## Frozen inputs

* **Sky** uses the [HI4PI](https://doi.org/10.1051/0004-6361/201629178)
  [Learn Astropy cube](https://github.com/astropy/astropy-data/blob/b0396162e2c42ac7c28d52665080925b9e1228e5/tutorials/FITS-cubes/reduced_TAN_C14.fits).
  Its 150 × 150 × 450 dimensions are the source of the WCS. Sky extraction
  drops the velocity axis. The two 2MASS cases use the first or all eight
  [M17 tiles](https://github.com/BowangLan/rastropy/tree/a4b82afb9b8337309500cc6892267709d8d50b4e)
  from the [2MASS All-Sky Atlas Image Service](https://doi.org/10.26131/IRSA121).
  Verify them against the [IRSA manifest](../development269/inputs.json).
  Use the original [Reproject 0.21.0 mosaic planner](https://reproject.readthedocs.io/en/stable/api/reproject.mosaicking.find_optimal_celestial_wcs.html).
  Prime the FK5 cache with one pixel conversion per input outside the
  clock. Import Reproject before installing the scope so its
  [existing scale function binding](https://github.com/astropy/reproject/blob/v0.21.0/reproject/_wcs_utils.py)
  stays unchanged. Property access still goes through the active scope.
* **Map** uses extension 1 of the [Herschel High Level Images SPIRE 350 μm
  map](https://irsa.ipac.caltech.edu/data/Herschel/HHLI/images/01m/SpireParallel/0110m7303_1342198565_SpireParallel_L25_PMP350_SPG14.0.fits),
  2,407 × 2,141 pixels. The [source record](../development264/radio/README.md)
  explains the distinction from the ESASky tutorial image.
* **Medium, large and super** read the [Legacy Surveys DR9 BASS CCD
  table](https://www.legacysurvey.org/dr9/files/#survey-ccds-camera-dr9-fits-gz)
  [from NERSC](https://portal.nersc.gov/cfs/cosmo/data/legacysurvey/dr9/survey-ccds-90prime-dr9.fits.gz).
  Verify it against the [survey checksum](https://portal.nersc.gov/cfs/cosmo/data/legacysurvey/dr9/legacysurvey_dr9.sha256sum).
  Start with 146,792 CCD records. Keep the first 1,024, first 16,384 or
  all 132,312 rows with [CCD_CUTS](https://www.legacysurvey.org/dr9/bitmasks/#ccd-cuts)
  equal to zero, preserving input order. The largest input represents
  33,127 exposures. Use the supplied reference pixels, sky reference
  points and CD coefficients in two-axis TAN models. These are linear
  projection-plane measurements. A CCD record is not a 4,032 × 4,096
  image processed pixel by pixel.

The 2MASS data are from the University of Massachusetts and IPAC/Caltech
with support from NASA and NSF. Caltech operates NASA/IPAC IRSA for NASA.
Herschel is an ESA space observatory with science instruments provided
by European-led Principal Investigator consortia and important NASA
participation. See the [Legacy Surveys acknowledgment](https://www.legacysurvey.org/acknowledgment/)
for BASS, the Bok telescope, the data processing teams and NERSC.

## What the clocks include

Use a release wheel and locked Python 3.12.16 environment on Linux x86-64.
Pin four persistent processes to the same logical CPU and run one at a
time with one numerical thread. Two are independent Astropy processes,
the third runs the alternative described below, and the fourth runs the
new scope. Keep interpreter startup, imports, network, data validation
and checking results outside the clock. Radiometric image pixels are
never resampled. Image operations start from prepared WCS objects.

* In each image visit run, in order, 512 selections, 8,192 scale
  calculations, 512 areas, 512 unit-bearing scale calls and 512
  sky-selection-plus-scale calls. The sky visit then takes 256 copies
  of the first cached 2MASS WCS and plans four mosaics. Enter and exit
  one scope per batch. Retain each output through the end of the batch
  and report per-call wall times. The alternative uses the earlier
  `accelerate_wcs_copies()` scope on the same calls.
* In each catalog visit run the [same FITS script](../../../examples/legacy_pixel_scales.py)
  exactly once, including opening and decompressing the table, selecting
  rows, building the models, computing both scales and area, converting
  units and writing a fresh FITS table. Close the file before stopping
  the clock. Do not fsync. The alternative replaces the WCS loop with
  vectorized NumPy column norms and absolute determinants on the already
  normalized CD matrices. It skips object construction and validation
  and only answers this particular question. Show it separately and
  exclude it from every claim about unchanged Astropy calls.

## Predeclared decision rule

A discarded warm-up runs each case once and checks exact dispatch counts
in each scoped process. Disable dispatch tracing for all measured visits.
Use six randomized balanced four-round blocks per image task and three
per catalog size, with the [fixed order generator](../development275/schedule.py).
Check every output in each batch against the stock warm-up. Compare FITS
headers, shapes, axis labels, units and five projected positions for
WCS results. Compare float64 bytes for quantities, scales and areas.
Check the complete output FITS file and measurement bytes for each catalog.
Reject unexpected warnings, mismatches or input drift. Record CPU time
and peak process RSS too. The latter includes setup and prior work.

Use the median of paired wall-time ratios. Compute percentile intervals
from 10,000 paired bootstrap resamples with NumPy seed 3602026 per task.
Show a gain only if the median exceeds 1.05× and the lower 95% bound is
above 1×. Report a slowdown if the median is below 0.95× and the upper
bound is below 1×. Label other results inconclusive. If the entire
stock-vs-repeat interval is not contained in [0.95, 1.05], mark the case
noisy and withhold a speed claim. Retain every measured round, including
slow or neutral outcomes. The intervals describe repeatability on that
host. Never compare absolute times across task hosts.

## Replay

From a clean checkout with uv, Rust, curl, unzip and taskset on Linux,
use a new output directory for each task.

```sh
out=$(mktemp -d)
for task in sky map medium large super
do
    bash docs/benchmarks/development360/measure.sh "$task" "$out/$task"
done
```

Set `PIXEL_INPUTS` to a directory containing `hi4pi.fits`, `hhli.fits`
and `survey-ccds-90prime-dr9.fits.gz` to avoid those downloads. Tile
files always come from the pinned Git objects. Each worker verifies the
[input hashes](study.py) before use. The [public job](../../../.github/workflows/wcs-pixels.yml)
saves the records for replay.

## Import compatibility repeat

The [first measurement](https://github.com/BowangLan/rastropy/actions/runs/50570984228)
used c81383b. It preceded a [fix to function identity outside a
scope](https://github.com/BowangLan/rastropy/commit/f8fe056c47c6312bbac7cfb0481e4e3d161f681b).
The environment checks now also verify identity before, during and
after a block in a separate interpreter. All timed expressions keep
using the original Astropy module in the original harness. Repeat all
five tasks on the corrected version. Use that second campaign for all
headlines regardless of its results. Preserve the first campaign in a
separate comparison and check all scientific outputs between campaigns.
