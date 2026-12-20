# Fermi LAT spacecraft positions from FITS to FITS

Processing eight weeks of spacecraft telemetry took **1.217 seconds
with Astropy and 0.864 seconds with Rastropy**. Both versions wrote
the same 163,054,080 bytes and kept all 852 gaps between intervals.

<picture>
  <source media="(max-width: 640px)" srcset="overview-mobile.svg">
  <img src="overview.svg" alt="4,076,144 positions. Closing the eight input files took 595 ms with Astropy and 279 ms with Rastropy, 2.13×. Converting coordinates took 132 ms and 90 ms, 1.46×. The full job took 1.217 s and 0.864 s, 1.42×.">
</picture>

Shorter bars mean less time. The first two comparisons enable one scope
at a time. The full job uses both. Its median **paired** speedup was
**1.42×** with a 95% interval of 1.416–1.438×. The close clock is a
separate replay. The coordinate clock is inside the full job.

[Download interactive charts](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development364/compare.html) ·
[Times and intervals](REPORT.md) · [Run protocol](METHOD.md) ·
[Behavior and limits](PROOF.md) · [Public run](https://github.com/BowangLan/rastropy/actions/runs/50590138203)

Save the HTML and open it locally. Choose a dataset and switch between
speedup and time saved. Expand a chart to see the calls and uncertainty.

## What changes in my code?

Use two fresh output paths. Supply the same ordered list of FT2 files
to the [spacecraft example](../../../examples/fermi_earth.py).
The [script guide](../../scripts.md#observatory-and-spacecraft-positions)
includes a one-file example and a command-line alternative.

```python
from examples.fermi_earth import track
import rastropy as rt

# Original Astropy
original = track(paths, "stock.fits")

# The same example with two Rastropy scopes
with rt.accelerate_geodetic(), rt.accelerate_fits_close():
    fast = track(paths, "both.fits")
```

| Original call | Scope | What changes |
|---|---|---|
| `hdus.close()` on leaving `with fits.open(...)` | `accelerate_fits_close()` | Astropy still decides when the record is released. [Rust](../../../rust/src/hstack.rs) copies the surviving fields together in blocks of 64 rows. |
| `EarthLocation.from_geodetic(...)` | `accelerate_geodetic()` | [Rust](../../../rust/src/geodetic.rs) converts degrees and metres to Earth-fixed positions on WGS84. Astropy constructs the output object. |

Opening, time checks, data selection, assembling the table and writing
the output still use the original libraries. Retaining the FITS record
itself can defer cleanup. See [how to keep columns](../../fits-columns.md#keeping-columns-after-a-fits-file-closes).

## When does each option help?

The bars show the same file job with **Astropy**, only the coordinate
scope (**Geo**), only the column copies (**Close**) and **Both**.
The speedup at right compares Both with Astropy.

<picture>
  <source media="(max-width: 640px)" srcset="job-mobile.svg">
  <img src="job.svg" alt="Full Fermi LAT jobs. 17,061 positions, no clear gain at 1.03×. 509,780 positions, 1.49×. 2,042,312 positions, 1.43×. 4,076,144 positions, 1.42×.">
</picture>

On eight files the time went from 1.217 s to 1.169 s with Geo alone,
894 ms with Close alone and 864 ms with both. Adding Close to Geo made
the full job **1.37× as fast**. The 17,061-row job missed the
predeclared 5% threshold. All comparisons here used a single machine.
The [earlier coordinate-only trial](../development363/README.md)
ran on other machines and is a separate measurement.

## What happens on close?

Astropy copies the stored fields of the surviving columns into separate
arrays. The table has 31 fields. Independent copies take 31 strided
passes through the mapped data. The new Rust implementation works a
block at a time to reuse recently read bytes.

<picture>
  <source media="(max-width: 640px)" srcset="close-mobile.svg">
  <img src="close.svg" alt="Time for HDUList.close with and without the close scope. Speedups by increasing input size were 1.07×, 2.15×, 2.26× and 2.13×.">
</picture>

The separate close replay touches the mapped pages first. Its chart
compares stock and the Close scope alone. At 509,780 rows the process
using only Geo also closed files 1.13× as fast, even though the replay
never called a geodetic method. Process state or memory layout can
affect these timings. We cannot attribute that difference to conversion.
The [report](REPORT.md) keeps all five timings, including that control.

## Recheck the evidence

From a synced repository with the measured revision in Git history,
run the following commands. The verifier checks the recorded input and
output identities, source files, schedules, dispatch counts and every
individual file time. The protocol describes how to repeat the experiment
with the original inputs.

```sh
study=docs/benchmarks/development364
export PYTHONPATH="$PWD"
uv run --locked --no-sync python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
node "$study/check_chart.mjs"
```
