# Comparison plan for missing-pixel repair

## Scope

Use the standard `interpolate_replace_nans(image, kernel)` call on two
observations of VV124 from [the Palomar LFC example data](https://doi.org/10.5281/zenodo.3254683).
The [Astropy API](https://docs.astropy.org/en/stable/api/astropy.convolution.interpolate_replace_nans.html)
defines the operation. [Zaritsky et al. 2024, page 8](https://pure.rug.nl/ws/portalfiles/portal/1065684953/Zaritsky_2024_AJ_168_69.pdf#page=8)
describe using it on flagged LIGHTS survey images. Our telescope, data,
masks, kernel and thresholds are our own study choices. The paper
provides evidence of use, with no estimate of adoption or speed.
These observations yield no additional votes in the ten-project mix.

## Data selection and controls

Use the published flat and object pairs 014 and 037 (g), 017 and 043
(i), with SHA-256 checks against the previously used archive manifest.
Read the full files with Astropy, remove a per-row mean of the inner
16 overscan columns and retain 2,048 data columns. Divide the flat by
its median and flag the object wherever the ratio falls outside the
inclusive interval 0.8 to 1.2. Use float32 data, the default Gaussian
kernel of standard deviation 2 pixels and Astropy's default zero fill.
Use central 512² and 2,048² windows from the first 4,096 rows and the
whole 4,096 by 2,048 rectangle. Prefixes overlap within each filter.

Also check the complete 4,128 by 2,048 frame in each band. The last
rows have extensive low response. These two known warning cases
must invoke the native guard once, decline and reproduce the reference
warning and every output byte. They are outside the repeated timings.
Exploratory reads and isolated timing probes preceded this plan.

Independently verify all eight inputs and outputs with [NumPy alone](oracle.py).
Check original stored FITS samples, Gaussian weights, data order, the
output image and all replacement bytes. Run Astropy in a separate process
without importing Rastropy and compare it with the installed wheel.
For a second input geometry, use the six bias frames as a 50,331,648
voxel cube. Mark only the highest value at each location if more than
50 ADU above the runner-up. Use a 3 by 3 by 3 binomial kernel. This
bounds the mask at one voxel per line of sight. Run in fresh processes
for parity and peak RSS. This check has no repeated timing claim.

## Timed calls

Freeze the source and test snapshots, wheel, sdist, verifier, study
scripts, controls and prior results before the repeated trials.
Use CPU 2 with single-thread settings, a warm local filesystem and no
other active build, qualification or test workers from this study.
A and B are the original stock function. C is the local helper with
the default callback and unchanged arguments. These roles share all
file and preprocessing code. At each size, in g then i order, run one
warmup of each role. Follow with all six permutations ABC, BCA, CAB,
ACB, CBA and BAC twice, rotating the starting permutation by the
zero-based case index. Each role occurs four times in each position.
The 18 warmups are profiled for native calls and dispatch. The 216
timed trials are unprofiled. Retain every observation and do not retry
automatically. Fail verification if any science, warning, identity or
dispatch check fails.

Measure from opening the flat through obtaining a new repaired image.
Also record the shorter window starting just before calling the public
helper. Both include output allocation. Exclude imports, pre-run garbage
collection, validation, snapshots and hashing. Check shape, scalar type,
byte order, strides, independence, flags, a reversible edit and the exact
unchanged bits at every originally finite site. Record process CPU and
cumulative peak RSS. The peak can include any earlier call.

## Decision rule

In every band, tier and window estimate median A divided by median C.
Jointly resample complete rounds 20,000 times with NumPy default_rng
seed 250. Use the 2.5th and 97.5th percentiles as the 95% interval.
Require the lower bound to reach 100 and the entire A/B interval to
lie in [0.95, 1.05] to qualify a window at 100×. The file-to-image
window is primary. A pass for the in-memory call applies only to
that call. A directional result requires the median A/B within this
range, the A/C interval excluding one, and the absolute departure of
A/C from one exceeding both 0.05 and twice the absolute A/B departure.
Otherwise label the direction inconclusive. No independence across
tiers or projects is assumed. These intervals assume exchangeable
rounds and do not address all shared-host drift or multiple testing.

## Secondary downstream function comparison

A public-code follow-up identified
[SImMER's image combination routine](https://simmer.readthedocs.io/en/stable/_modules/simmer/image/).
Fix its version to [1.1.1](https://pypi.org/project/simmer/1.1.1/).
Run [the selected definitions](registration.py) in separate reference
and candidate processes and require equality of registration offsets,
repaired frames, plot inputs and metadata, final FITS bytes, the text
file and original input files. Earlier one-call validation checked the
assembly before this secondary timing plan was frozen.

Use two overlapping 800 by 800 cutouts from each band offset by five
rows and three columns. They simulate a dither using a single exposure.
Retain the quick-look path, float64 data and a Gaussian standard deviation
of one pixel from the downstream source. The function definitions come
from the pinned wheel without edits. Supply the globals required by this
branch and bind the interpolation name to the measured implementation.
Replace plot rendering with a recorder. The study neither imports the
whole SImMER distribution nor reproduces its legacy pandas environment.

After the main measurements, time the complete selected `create_im`
function call, including FITS input, kernel construction, interpolation,
peak finding, registration, combination, writing FITS and shift files,
and collecting plot inputs. Cutout production, imports, clearing output
files in a private temporary directory and checking returned artifacts
are outside the clock. Run the same 12 balanced rounds on CPU 2 in g
then i with starting order rotated by band index. Trace dispatch only
on the six warmups. Require two Rust calls per candidate warmup and
none for either stock role. Keep all 72 timed calls, use the same
paired intervals and decision rule, and report this secondary sample
separately. No additional project vote is available.
