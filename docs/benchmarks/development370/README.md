# Reading FITS headers with Astropy and Rastropy

A Hubble COS exposure list took **39.25 ms** using `fits.getheader` and
**15.29 ms** with the same calls inside `rt.accelerate_fits_getheader()`.
That is **2.58×** as fast. Opening each exposure once in Astropy took
**22.34 ms**, so the advantage over that version was **1.46×**.

<picture>
  <source media="(max-width: 640px)" srcset="overview-mobile.svg">
  <img src="overview.svg" alt="Hubble exposure list in 39.25, 22.34, 30.23 and 15.29 milliseconds for getheader, open once, Rastropy card scan and direct headers. Catalog schemas took 14.39, 14.47, 13.34 and 10.42 milliseconds in the same order.">
</picture>

[Download interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development370/compare.html)
· [Example](../../../examples/fits_exposure_inventory.py)
· [Run on 11.76 MB of Hubble data](../../scripts.md#read-an-exposure-list-from-fits-headers)
· [Times, intervals and memory](REPORT.md)

Each group uses a separate linear time scale. Shorter is faster. In
the interactive version, switch baselines to see what changes when
you already use `fits.open`. View times saved or display the repeat
workers and expand the code.

## Which approach should I use?

| Method | What happens when the code needs two headers |
|---|---|
| Astropy · getheader | Open the file twice. Astropy builds the HDUs needed to return the primary and extension headers. |
| Astropy · open | Open once and take both headers from one HDU list. |
| Rastropy · scan | Keep both calls. The existing `accelerate_fits()` scope uses Rust to split card images while Astropy manages the file. |
| Rastropy · direct | Keep both calls. Rust checks the layout and reads the selected header blocks. Python creates fresh Astropy headers with lazy values. |

```python
from astropy.io import fits
import rastropy as rt

# Original calls on a local exposure
primary = fits.getheader(path)
events = fits.getheader(path, ext=1)

# Astropy alternative when you can change the caller
with fits.open(path) as hdus:
    pair = hdus[0].header, hdus[1].header

# Keep the original calls and change how the headers are read
with rt.accelerate_fits_getheader():
    fast_primary = fits.getheader(path)
    fast_events = fits.getheader(path, ext=1)

assert primary == pair[0] == fast_primary
assert events == pair[1] == fast_events
```

All three return ordinary editable headers. The direct scope preserves
independent copies between calls and sees subsequent file changes.
Keep this scope separate from `accelerate_fits()`. When the image parser
has been replaced, the direct reader steps aside. [See the exact input
limits](PROOF.md). For a single scalar keyword in an empty primary,
compare [the smaller getval operation](../development369/README.md).

## How much time goes into creating the headers?

Each task below returns the two headers for every file. It stops
before looking up the science keywords. The four groups contain 15
JWST NIRSpec images, eight Hubble COS event files, two Legacy Survey
tables and two SDSS quasar catalogs.

<picture>
  <source media="(max-width: 640px)" srcset="pairs-mobile.svg">
  <img src="pairs.svg" alt="Direct read versus Astropy getheader. JWST 31.66 to 5.43 ms, 5.85×. Hubble 20.94 to 4.85 ms, 4.34×. Legacy Survey 3.61 to 1.00 ms, 3.61×. SDSS 3.25 to 0.855 ms, 3.82×.">
</picture>

## What if I already open each file once?

The Hubble example reads two association tables and checks the
observation time, association, wavelength and FP position for each
exposure. Using one HDU list per exposure eliminates three of
the four opens per exposure and reuses the primary header. The catalog
example already needs only one extension per file. Both Astropy
approaches have similar times there.

<picture>
  <source media="(max-width: 640px)" srcset="once-mobile.svg">
  <img src="once.svg" alt="Compared with Astropy opening the file once, the direct scope is 1.46× faster for Hubble diagnostics and 1.39× for catalog schemas.">
</picture>

<picture>
  <source media="(max-width: 640px)" srcset="pairs-once-mobile.svg">
  <img src="pairs-once.svg" alt="Compared with one Astropy open per file, direct header reads are 3.70× for JWST, 2.94× for Hubble, 2.54× for Legacy Survey and 3.18× for SDSS.">
</picture>

The complete catalog example also asks Astropy to parse all 409
column names and formats. This helps explain why gains on constructing
headers alone need not translate to the same reduction in total time.

## Evidence and limits

The six tasks use **warm local files**. The 29 files occupy 5.27 GB.
Their first two padded headers occupy 855,360 bytes in total. Only the
association lists need any table rows. These clocks exclude downloads,
image data, catalog columns, calibration and user interface time.
The [protocol and archive credits](METHOD.md) identify the observing
programs, notebook, files, choice of methods and schedule.

The [initial job](https://github.com/BowangLan/rastropy/actions/runs/50613718422/attempts/1)
timed out connecting to the Legacy Survey archive before any trial.
The [complete job](https://github.com/BowangLan/rastropy/actions/runs/50613718422/job/156178165283)
used the same [source revision](https://github.com/BowangLan/rastropy/commit/3f769106ff29aa28e45a9f6fc4bf229b14418da1),
schedule and input hashes. All 3,840 timed invocations matched the
independent answers. All 24 first-worker versus repeat intervals stayed
inside 0.95–1.05. All 48 rounds per task are included. Speedups use
within-round ratios, so dividing the displayed median times can give
a slightly different value. These tasks add no votes to the
[ten-project estimate](../../workflow-timings.md).

To verify the saved records and regenerate the charts from a checkout
with the measured commit in local history, use the commands below.
A shallow clone can omit `--git` to skip the historical source comparison.

```bash
study=docs/benchmarks/development370
export PYTHONPATH="$PWD/src:$PWD"
uv run --locked --no-sync python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
node "$study/check_chart.mjs"
```
