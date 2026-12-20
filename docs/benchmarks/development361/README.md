# How much do Python lists cost in a sky search?

Searching 899,259 ZTF DR24 objects and saving 420,574 matches took
**32.84 s in Astropy** and **1.06 s in Rastropy**. We kept the original
calls and both Python lists. When we could change how the data arrived,
**stock Astropy with NumPy arrays finished in 130 ms**.

[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development361/compare.html) ·
[All times, intervals and memory use](REPORT.md) ·
[Example script](../../../examples/ztf_angle_lists.py) ·
[Reproduce the experiment](METHOD.md#reproduce)

Open the saved HTML offline. Pick an operation and turn on **Astropy with arrays**
to see the effect of changing the input. **Stock repeat** shows a second
stock process running identical code. In each row, a shorter bar means
less elapsed time. The scale resets for each row.

## 1. Build positions from two lists

<picture>
  <source media="(max-width: 640px)" srcset="positions-mobile.svg">
  <img src="positions.svg" alt="Building SkyCoord from two numeric lists ran 65.29× as fast for 16,384 positions, 77.13× for 131,072 and 66.49× for 899,259.">
</picture>

```python
from astropy.coordinates import SkyCoord
import rastropy as rt

# ra and dec are lists of Python floats, one pair per object.
sky = SkyCoord(ra, dec, unit="deg", frame="icrs")
with rt.accelerate_angle_lists():
    sky = SkyCoord(ra, dec, unit="deg", frame="icrs")
```

[Astropy](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/angles/core.py)
normally builds an angle for each element. [Rust](../../../rust/src/angle_lists.rs)
checks and collects the two numeric lists into separate arrays. Astropy
still creates the frame, checks latitude and handles longitude wrapping.
The measured constructor starts inside the scope. On the full partition
it took **32.281 s vs. 487 ms**. The paired speedup was **66.49×**
with a 95% interval of **65.93–66.89×**. Supplying float64 arrays directly
to stock Astropy took **4.785 ms**.

## 2. Include the rest of the search

<picture>
  <source media="(max-width: 640px)" srcset="catalog-mobile.svg">
  <img src="catalog.svg" alt="The complete Parquet to FITS task ran 18.36×, 30.81× and 31.05× as fast. It kept 12,799, 41,131 and 420,574 matches respectively.">
</picture>

```python
from examples.ztf_angle_lists import cone_search

with rt.accelerate_angle_lists():
    matches = cone_search(path, destination, 899_259)
```

The job reads object ID, RA and Dec from one [ZTF Parquet partition](METHOD.md#question-and-data),
builds the coordinates, measures separation from ICRS (17°, −28°),
keeps radii at most 2° and writes a new FITS file. The clock includes
scope entry and exit and the constructor above. The two times overlap.
On the full partition we saved **31.78 s** per job by difference of
medians. The paired speedup was **31.05×** (95% interval **30.63–31.34×**).

If your reader already provides arrays, keep them together. The
[example](../../../examples/ztf_angle_lists.py) accepts `array=True`
or `--array` to avoid creating Python lists. We matched the precision
of those lists by converting the stored float32 values to float64.
The array run uses unmodified Astropy.

## 3. Collect individual measurements in a table

<picture>
  <source media="(max-width: 640px)" srcset="table-mobile.svg">
  <img src="table.svg" alt="Building a QTable from IDs and scalar angles ran 28.21×, 34.58× and 49.34× as fast across the three selections.">
</picture>

```python
from astropy.table import QTable

# measurements is a list of scalar Angle objects.
table = QTable({"objectid": ids, "radius": measurements})
with rt.accelerate_angle_lists():
    table = QTable({"objectid": ids, "radius": measurements})
```

For 420,574 individual measurements, this separate call went from
**2.584 s to 52.45 ms**, a **49.34×** gain (95% interval **48.79–49.52×**).
[Rust](../../../rust/src/quantity.rs) collects compatible scalar angle
buffers. Astropy supplies the column semantics. Preparing the scalar
objects is outside the clock. If the radii already form an Angle array,
passing that directly to stock QTable took **0.774 ms**.

## What the comparison establishes

* The [predeclared study](METHOD.md) used 24, 20 and 16 balanced
  rounds on nested parts of one catalog. Each size ran on a single
  CPU on its own worker. The nine stock-repeat intervals all fell
  inside the 0.95–1.05 range. Speedups are medians of paired wall
  times, which can differ from ratios of the displayed medians.
* All four variants agreed byte for byte within each size, including
  the full FITS file. There were 240 measured searches and 240
  separate table calls. [Stock-only comparisons](PORTABILITY.md)
  show why the same radius can differ in its last bits across machines.
  The IDs and selection stayed identical in these checks.
* [Input limits](../../coordinate-batches.md#lists-of-numbers-or-angles),
  [proof obligations and tests](PROOF.md) explain which values use Rust
  and what remains empirical. These nested measurements describe one
  example. They add no projects to the [ten-project comparison](../../workflow-timings.md).

## Verify the published numbers

From a checkout with the [measurement revision](https://github.com/BowangLan/rastropy/tree/b8a66248cfc1ac1c95631922fe92eacd76fb31d9)
and both [stock probe revisions](PORTABILITY.md) in its history, run

```sh
uv sync --locked --python 3.12
study=docs/benchmarks/development361
PYTHONPATH=. uv run --locked --no-sync python "$study/verify.py" --git
PYTHONPATH=. uv run --locked --no-sync python "$study/analysis.py" | cmp - "$study/REPORT.md"
PYTHONPATH=. uv run --locked --no-sync python "$study/charts.py" --check
node "$study/check_chart.mjs"
uv run --locked --no-sync pytest -q tests/test_angle_list_charts.py
```

Omit `--git` for a source archive. The [raw records](REPORT.md#output-and-resource-checks)
pin the measured source and binaries. The current example imports
PyArrow inside the reader so chart verification can run without it.
To rerun the clocks, use the recorded source and the [measurement commands](METHOD.md#reproduce).
