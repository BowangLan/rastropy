# Reading Kepler and SDSS FITS metadata

We measure the cost of extracting the keyword, value and comment
from each FITS card. We also time `Table.read` and an entire transit
search. This [workflow](../../../.github/workflows/fits-fields.yml)
runs two studies on separate x86-64 Linux hosts. Each job uses one
logical CPU, one numerical thread, a release wheel and CPython 3.12.16
with Astropy 7.2.4 and NumPy 2.5.5. Use a fixed hash seed, offline
science inputs during measurement and fresh interpreters per arm per round.

## Files and operations

Use the [17 Kepler-69 light curves and query](../development215/notebook/data.json)
with the [existing acquisition script](../development272/kepler_inputs.py).
For the file study, also use the
[SDSS DR12 quasar superset](https://data.sdss.org/sas/dr12/boss/qso/DR12Q/Superset_DR12Q.fits).
Verify all checksums before measurement. Perform one audited warmup of
each arm followed by 16 measured rounds of four arms, using four balanced
blocks from the [shared schedule](../development275/schedule.py).

* Stock and Control each run Astropy without importing Rastropy.
* Previous enables FITS acceleration and unit parsing on this wheel.
* Current adds `accelerate_fits_cards()` to Previous. Both use the
  original `Table.read(path, hdu=1)` with default masking and units.

Each worker first prepares independent, unparsed Card instances from
the images of all 4,527 cards across the Kepler files. It times five
tasks in order. Read one quarter (1,639 rows), eight (31,446), all
seventeen (69,302), the SDSS catalog (546,856) and then unpack the
prepared cards with `list(map(tuple, cards))`. The final task isolates
the sequence operation. File reads include interpretation and disk
access on warm caches. Each task includes scope entry and exit once.
Report elapsed and process CPU clocks, plus the cumulative process
peak RSS through validation. The two controls also run the same empty
ExitStack. Keep every visit, including timing outliers.

Check per-visit equality of typed ordered metadata, column names,
classes, selected unit state, data and mask bytes, shapes, strides, flags,
descriptions, formats and warning category, text and source location.
For card unpacking compare all returned fields and ordered instance
dictionaries by type name and representation. Require restoration and
positive Rust card counts on each Current warmup task. No file task
contributes a separate project vote.

## Full Lightkurve notebook

Reuse the [17-cell notebook protocol](../development299/METHOD.md),
[launcher](../development215/notebook/measure.py) and
[observer](../development215/notebook/observer209.py).
Use one audited warmup per arm and eight measured rounds in two balanced
blocks. Stock and Control use the original packages. Previous enables
the earlier transit search, clipping, binning, slicing and unit parsing.
Current adds both FITS acceleration and card indexing. The file study
isolates the latter. Scope setup is inside the whole-process clock.
Use one local search result and the 17 original light curves. Verify
the recorded observations for every cell, including nine inline plots,
the pinned products, no external requests, dispatch and restoration.

Only the elapsed time from process launch to exit contributes to the
project comparison. This includes imports, offline checks and recording
the observations. Report cell 8, which loads light curves, separately.
Search cells 15 and 32 are a check on work unrelated to FITS.

## Decision rule and replay

Use medians of within-round elapsed ratios. Resample whole paired
rounds 10,000 times with NumPy default_rng(2782026) and report the 2.5
and 97.5 percentiles of median ratios. Require the entire Stock / Control
interval to lie in [0.95, 1.05] to report a speedup. Require median
above 1.05 and lower bound above 1 for a gain. Call a loss if the median
is below 0.95 and the upper bound below 1. Otherwise the difference is
inconclusive. Require a stable lower bound above 100 for a 100× project
vote. No timing-based exclusions or retries.

Run on the measured revision with uv, Rust, curl and unzip. The file
and notebook jobs use separate fresh directories.

```sh
bash docs/benchmarks/development339/measure.sh tables "$(mktemp -d)"
bash docs/benchmarks/development339/measure.sh kepler "$(mktemp -d)"
```
