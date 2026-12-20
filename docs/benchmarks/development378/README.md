# How fast are common Astropy calls?

**10 faster, one slower.** We chose 11 names from public notebooks
and libraries before timing the examples. Building coordinates for
546,856 SDSS objects took **5.61 ms with Astropy** and **1.60 ms
with Rastropy**. Attaching units one number at a time took **7.61 ms**
and **8.74 ms**. For that loop we recommend leaving the scope off.

[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development378/compare.html)
and open the saved HTML file locally. Select a row to see both code
samples. Sort by speedup or time, show the other workers or switch to
percent of time saved. [Read the timing table](REPORT.md) ·
[See which calls qualified](SOURCES.md) · [Get the examples](../../../examples/common_calls.py)

<picture>
  <source media="(max-width: 640px)" srcset="overview-mobile.svg">
  <img src="overview.svg" alt="Astropy and Rastropy elapsed times with one speedup per row. For these inputs the gains range from 1.27× for Table.read to 27.84× for fits.info. The scalar Quantity loop is slower at 0.87×.">
</picture>

Read each row separately. Blue shows stock Astropy. The red method
name is the Rastropy scope and the red bar includes entering and
leaving it once per batch. Shorter is faster. The speedup is the
median of 48 paired ratios. It can differ slightly from dividing the
displayed times. None of the 11 cleared 100×.

## Change one block, keep the Astropy call

This example takes two existing float64 degree arrays, `ra` and `dec`,
with units attached. The timed arrays came from the SDSS DR12Q
superset. File access and unit attachment are outside this timer.

```python
import numpy as np
import rastropy as rt
from astropy.coordinates import SkyCoord

original = SkyCoord(ra=ra, dec=dec)

with rt.accelerate_coordinates():
    fast = SkyCoord(ra=ra, dec=dec)

np.testing.assert_array_equal(fast.ra.degree, original.ra.degree)
np.testing.assert_array_equal(fast.dec.degree, original.dec.degree)
```

With ordinary ICRS angles already in range, Rust checks the columns
and the [Python wrapper](../../../src/rastropy/coordinates/_batch.py)
can construct Astropy objects directly. Other argument forms can
follow different paths. For example, two [Python lists](../development361/README.md)
need a separate conversion step.

## Where do the two implementations differ?

The first links point to the Astropy 7.2.4 implementations. The
second column links to the measured Rastropy bindings. The third
explains which work runs in Rust. Use the scopes on the main thread
around the batch with stable input files and arrays.

| Original Astropy code | Rastropy scope after `rt.` | What changes on these inputs |
|---|---|---|
| [`fits.open`](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/hdu/hdulist.py#L44) | [`accelerate_fits_open()`](../../../src/rastropy/_fits_open.py) | [Find image extents](../../../rust/src/fits_getheader/info.rs). Astropy maps the pixels and closes the file. |
| [`Table.read`](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/connect.py#L120) | [`accelerate_fits_tables()`](../../../src/rastropy/_fits_valid.py) | [Check for missing values](../../../rust/src/fits_valid.rs) in packed FITS records. Astropy builds the table. |
| [`fits.getdata`](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/convenience.py#L131) | [`accelerate_fits_getdata(unsigned=True)`](../../../src/rastropy/_fits_getdata.py) | [Decode the unsigned CCD values](../../../rust/src/fits_image.rs) in a single pass. |
| [`Table`](https://github.com/astropy/astropy/blob/v7.2.4/astropy/table/table.py#L1441) | [`accelerate_table_records()`](../../../src/rastropy/table/_records.py) and [`accelerate_fits_text()`](../../../src/rastropy/_fits_text.py) | [Gather independent columns](../../../rust/src/hstack.rs#L128) and [decode fixed-width names](../../../rust/src/fits_text.rs). |
| [`fits.getheader`](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/convenience.py#L99) | [`accelerate_fits_getheader()`](../../../src/rastropy/_fits_getheader.py) | [Locate the cards](../../../rust/src/fits_getheader.rs) for editable Astropy headers. |
| [`SkyCoord`](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/sky_coordinate.py#L181) | [`accelerate_coordinates()`](../../../src/rastropy/coordinates/_batch.py) | [Validate pairs of angles](../../../rust/src/sky_batch.rs) in degrees. |
| [`fits.getval`](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/convenience.py#L269-L300) | [`accelerate_fits_getval()`](../../../src/rastropy/_fits_getval.py) | [Read a primary keyword](../../../rust/src/fits_getval.rs) without constructing the full header. |
| [`WCS`](https://github.com/astropy/astropy/blob/v7.2.4/astropy/wcs/wcs.py#L557) | [`accelerate_wcs_headers()`](../../../src/rastropy/wcs/_header.py) | [Prepare header and SIP arrays](../../../rust/src/wcs_header.rs) for Astropy and WCSLIB. |
| [`fits.info`](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/convenience.py#L810) | [`accelerate_fits_info()`](../../../src/rastropy/_fits_info.py) | [Extract extension summaries](../../../rust/src/fits_getheader/info.rs). Astropy formats the text. |
| [`Quantity`](https://github.com/astropy/astropy/blob/v7.2.4/astropy/units/quantity.py#L412) | [`accelerate_quantities()`](../../../src/rastropy/_quantity_scope.py) | The measured scalar loop delegates to Astropy. Only the additional list case uses [Rust collection](../../../rust/src/quantity.rs). |
| [`Unit`](https://github.com/astropy/astropy/blob/v7.2.4/astropy/units/core.py#L2018) | [`accelerate_unit_parsing()`](../../../src/rastropy/_unit_text.py) | [Parse common expressions and narrow suggestion searches](../../../rust/src/unit_text.rs). Astropy still raises the errors. |

## FITS image calls

<picture>
  <source media="(max-width: 640px)" srcset="images-mobile.svg">
  <img src="images.svg" alt="fits.open 2.27×, getdata 1.74×, getheader 10.52×, getval 20.01× and info 27.84×.">
</picture>

The four JWST rows use 15 NIRSpec files. `fits.open` retains 30
science and error arrays after close. Accessing all the mapped
pixels would add work. `fits.getval` retrieves one detector name
per file without a cache. `fits.info` writes the same 8,670
characters to a memory buffer. The five M13 `getdata` calls
decode every unsigned pixel. See [the repeat on two hosted CPUs](../development376/CONFIRMATION.md)
for how hardware can affect the savings.

## Tables and coordinates

<picture>
  <source media="(max-width: 640px)" srcset="sky-mobile.svg">
  <img src="sky.svg" alt="Table.read 1.27×, Table(records) 4.67×, SkyCoord 3.51× and WCS 3.70× on the selected inputs.">
</picture>

`Table.read(path)` starts from a file. `Table(records)` starts from
a fresh FITS record array, copies the columns and decodes names.
These have different outputs and baselines. `SkyCoord` uses the
same objects in the sky as these two rows. `WCS` constructs
20 projections from ten TESS exposures with headers already in memory.

## Why does Quantity get slower?

<picture>
  <source media="(max-width: 640px)" srcset="units-mobile.svg">
  <img src="units.svg" alt="Quantity on a number 0.87×, Unit on the public string set 11.47×. The extra Quantity collection timing failed the repeat check.">
</picture>

`u.Quantity(value, u.deg)` calls Astropy once per float inside the
scope. Dispatch adds time without any Rust batching in that loop.
The **extra** `u.Quantity(points, u.deg)` example starts with a list
of existing scalar quantities and returns one array. Its two
Rastropy workers took 0.327 ms and 0.312 ms. The repeat interval
extended to 1.079, past the 1.05 limit. We withhold the speedup.

`u.Unit(word)` uses 102 strings from real package code. Fourteen
raise `ValueError` in the default registry. The timing includes
generating suggestions, catching the failures and keeping the
messages. A workload containing only known unit names can differ.

## Evidence and limits

The [two surveys](SOURCES.md) describe static source code. A call
site is counted even if it never runs. An inner loop counts once.
Using the same argument names cannot establish runtime type, duration
or eligibility for an optimized path. Keep these 11 examples separate
from the [ten project measurements](../../workflow-timings.md).

We checked all **2,304 timed calls or batches** and 48 warm-ups.
The [observations](outcome.py) include content, storage, edits and
round trips, warnings, selected exceptions and dispatch. We also
checked [14 deliberately wrong outcomes](negative.py). These are
empirical checks on 31 FITS files and a fixed unit sample.
[The protocol](METHOD.md#what-must-match) states what must match.
[Unsigned pixel conversion](../development376/PROOF.md) is an
example of a separately proven arithmetic property. No such proof
extends to every input of these public methods.

## Reproduce and verify

[Run the measurements with uv](METHOD.md#reproduce-with-uv).
Use the [measured source](https://github.com/BowangLan/rastropy/tree/467168233005403067a1dc8280b45bd36a6c03d2)
to reproduce the release. From a current clone with full Git history,
check the public records without downloading the data.

```bash
uv sync --locked --python 3.12
study=docs/benchmarks/development378
export PYTHONPATH="$PWD/src:$PWD"
uv run --locked --no-sync python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
node scripts/check_method_comparison.mjs "$study"
```

After running the measurements, use the same wheel and local inputs
to execute both code columns for every row.

```bash
PYTHONPATH="$out/common/site:$PWD" "$out/common/tools/bin/python" -Bs \
  "$study/check_examples.py" "$out/common"
```
