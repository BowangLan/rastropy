# CCD comparison plan

## Scope and data

Use [the Tollerud and Craig LFC data](https://doi.org/10.5281/zenodo.3254683)
and the [same VV124 recipe](../development250/design.md) as the earlier
interpolation study. [The CCD reduction guide](https://www.astropy.org/ccd-reduction-and-photometry-guide/v/dev/notebooks/02-02-Calibrating-bias-images.html)
describes overscan subtraction and trimming. Its [mask example](https://www.astropy.org/ccd-reduction-and-photometry-guide/v/dev/notebooks/08-02-Creating-a-mask.html)
provides further context. The slices, selection cuts and interpolation
kernel are study parameters. No workflow or user weights change.

All paths use the same local input bytes. Verify all 14 files against
[the existing manifest](inputs.json). Calculate the expected images,
kernels, flagged sites, replacements and full repaired arrays using
[NumPy directly on the raw words](oracle.py). Preserve independent
stock-only and installed-wheel checks before timing. Require byte-equal
outputs, writable independent C-order float32 images and no unexpected
warnings. Test both untrimmed images as warning cases with unchanged
unresolved pixels and original warning text. These are outside repeated
measurement, as in the earlier study. The six timed cases are the
overlapping 512 × 512, 2,048 × 2,048 and 4,096 × 2,048 windows in g and i.
They are related observations of one field.

## Reduction roles

Each trial reads both complete files through Astropy. The first four
roles call `fits.getdata(header=True, memmap=False)` on each. Subtract
the mean of columns 2056 through 2071 independently in each row, retain
the first 2048 columns and divide the corrected flat by its median.
Set corrected science pixels to NaN where the flat ratio falls outside
[0.8, 1.2], take a central window from the first 4096 rows, construct
`Gaussian2DKernel(2)` and repair using the default callback. The fifth
role performs the same calculation with its own API. It maps the stored
words through Astropy, computes the same median using integer counts,
produces the window directly and repairs the private output.

| Role | FITS and array preparation | Interpolation |
|---|---|---|
| A and B | Stock Astropy and NumPy | Original Astropy |
| C | Same as A and B | Public Rastropy function introduced in the preceding study |
| D | Same source inside `accelerate_fits()` | Same as C |
| E | Explicit `prepare_ccd_image` helper | Optional kernel argument to that helper |

D measures the existing calls with a context and an import change. E
requires rewriting the array preparation. Keep them separate. A/D and
A/E describe the full effect, C/D and C/E the incremental effect given
the interpolation accelerator. D/E compares the two new options.
None can qualify an entire downstream project.

Use ten balanced rounds per case. Rotate ABECD through role labels
and then reverse each sequence. Rotate the starting order by the
zero-based case index, size first and then g before i. Each role occurs
twice per position and each ordered pair occurs twice in neighboring
positions within a round. Begin each case with one warmup per role.
Record 300 measured calls and 30 warmups. The main clock includes scope
setup, reads, numeric work, allocations, kernel construction and scope
teardown. Imports and input path construction are outside. For A through
D also report the sum of the two nested read times. This excludes
scope setup and teardown, so the batch comparison is the preferred
measurement of the FITS scope itself.

## Unchanged FITS calls

Use the first one, six, then fourteen images in sorted filename order.
The 14 images comprise six bias frames, six flats and two objects.
Each has 4,128 × 2,080 stored samples. Keep the images and headers alive
until all files have been read and the clock stops. A and B directly
use the original prebound `getdata` function. In this separate study C
adds the FITS scope around the same calls, including entry and exit.
Verify all image bytes against an independent big-endian signed read
with a 32768 offset and every serialized header against the stock run.
No float conversion, overscan reduction or interpolation is performed.

Use the six orders ABC, BCA, CAB, ACB, CBA, BAC twice each. Rotate the
starting sequence by size index and warm up each role once. Retain
108 measured batch calls and nine warmups. These windows overlap in
files and each trial is a fresh read. Do not interpret them as 108
distinct astronomical datasets.

## Measurement and decisions

Run the reduction comparisons first, then batches in a fresh process.
Use the installed wheel, Python 3.12.16, Astropy 7.2.4 and NumPy 2.5.5.
Pin CPU 2, set the numerical libraries to one thread and use warm local
files. No simultaneous project builds, tests or other measurements.
Pre-run collection, dispatch and native profiling on warmups, and
post-call verification are outside the measured intervals. No profiling
is active during timed runs. Time includes all requested allocations.
Record process CPU time and cumulative peak RSS. RSS can include earlier
roles and validation. Retain every trial. No automatic retries.

The ratio of medians divides the original time by the candidate time.
Use a paired percentile bootstrap with 20,000 draws of whole rounds,
seed 251, and the 2.5th and 97.5th percentiles. For a 100× result against
stock require the lower bound to reach 100 and the complete A/B interval
to lie in [0.95, 1.05]. For a directional label require A/B's median in
that range, the comparison interval excluding one, and a departure
from one exceeding both 0.05 and twice the absolute A/B median drift.
Otherwise the result is inconclusive. Apply the rule independently to
each window. Report failed controls and regressions. The intervals
assume exchangeable rounds and have no family-wide error correction.
The control cannot rule out all shared-host or data selection effects.

Exploratory profiling and parity checks precede the sealed plan. The
plan binds inputs, code, software artifacts, comparison results, tests
and verifier before any repeated measurement. The release, plan and
all preconditions must verify before launching the two timed workers.
