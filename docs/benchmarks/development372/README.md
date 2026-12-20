# Summarizing FITS files with Astropy and Rastropy

Listing the 222 headers in a collection of 56 FITS files
took **75.03 ms with Astropy** and **2.76 ms with Rastropy**. The
**27.13×** speedup includes writing and closing the same 22,530-byte
report. Using only Rust card splitting took 62.50 ms.

<picture>
  <source media="(max-width: 640px)" srcset="overview-mobile.svg">
  <img src="overview.svg" alt="Write the inventory in 75.03 ms with Astropy, 62.50 ms with Rust card splitting and 2.761 ms with Rust summary extraction. Printing Hubble COS summaries ran 22.45× as fast and TESS ran 23.01× as fast.">
</picture>

[Download interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development372/compare.html)
· [Try the Hubble example](../../scripts.md#list-the-extensions-in-a-directory)
· [All intervals, CPU and memory](REPORT.md)

Shorter bars mean less time. Compare within each group. The printed
summaries go to a memory stream, as in captured notebook output. The
report goes to a new local text file. All 56 FITS files together take
up 5.63 GB, but only 1.91 MB are padded headers. These operations skip
large image and table payloads.

## What code changes?

```python
from astropy.io import fits
import rastropy as rt

# paths is a list of local FITS filenames
original = [fits.info(p, output=False) for p in paths]
with rt.accelerate_fits_info():
    accelerated = [fits.info(p, output=False) for p in paths]

assert original == accelerated
```

Omit `output=False` to print each summary. Pass `output=stream` for
a text report. The [benchmark script](../../../examples/fits_file_inventory.py)
shows all three cases.

| Version | How it gets the information |
|---|---|
| [Astropy](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/convenience.py#L810-L850) | Open a file, build the HDUs and ask each for its summary. |
| [Rastropy · cards](../../../src/rastropy/_fits_image.py) | `accelerate_fits()` splits header cards in Rust. Astropy still builds the HDUs. |
| [Rastropy · summary](../../../src/rastropy/_fits_info.py) | `accelerate_fits_info()` gets the counts, names, types, dimensions and formats from a [Rust scan](../../../rust/src/fits_getheader/info.rs). |

Astropy formats the output in all three versions. If any HDU is
unsupported, the new scope sends the entire call to Astropy before
writing anything. Existing `HDUList.info()` calls stay unchanged.
[See the conditions and parity limits](PROOF.md).

## What if I already use Rust card splitting?

The saved report ran **22.51×** as fast with the dedicated scope.
Choose the scope before the loop. Use one at a time.

<picture>
  <source media="(max-width: 640px)" srcset="cards-mobile.svg">
  <img src="cards.svg" alt="Change baseline to Rastropy card splitting. Writing the inventory takes 62.50 ms with card splitting and 2.761 ms with the dedicated summary reader.">
</picture>

## Printing one summary per file

<picture>
  <source media="(max-width: 640px)" srcset="printed-mobile.svg">
  <img src="printed.svg" alt="Printed fits.info speedups over Astropy. Hubble 22.45×, JWST 22.57×, Kepler 27.61×, TESS 23.01×, Legacy Surveys 19.10× and SDSS 23.67×.">
</picture>

These are [calls found in public teaching notebooks](../development368/REPORT.md).
The chart measures preparing and writing the text. Notebook display
and network downloads happen outside this comparison.

## Returning a list of tuples

<picture>
  <source media="(max-width: 640px)" srcset="returned-mobile.svg">
  <img src="returned.svg" alt="fits.info with output=False. Hubble 22.89×, JWST 23.76×, Kepler 29.09×, TESS 23.67×, Legacy Surveys 20.13× and SDSS 24.44×.">
</picture>

Every call was checked against [expected values](reference.json)
derived from the file bytes. That includes the distinction between
a tuple of FITS axes for an image and a string such as `1600R x 4C`
for a table. The [method](METHOD.md) describes the 13 tasks and
the two independent processes per implementation. All repeat checks
passed. The reported ratios are medians of 48 paired rounds.
The saved report's paired 95% interval was **26.89–27.29×**.

These are warm local metadata operations. They supply no further
votes for the [ten-project comparison](../../workflow-timings.md).

## Verify the results

[Measured revision](https://github.com/BowangLan/rastropy/commit/48066e8d774297bb5fa2544373778aaea3d7aa64)
· [Hosted job](https://github.com/BowangLan/rastropy/actions/runs/50617917579/job/156188782768)
· [Raw record hashes](pins.json)
· [Download and repeat the study](METHOD.md#reproduce)

From a checkout with the measured revision in Git history, use uv
and Node from the repository root. The saved results check requires
no data download. Omit `--git` to check the records without looking
up the measured commit in a shallow checkout.

```bash
uv sync --locked --python 3.12 --no-install-project
export PYTHONPATH="$PWD"
study=docs/benchmarks/development372
uv run --locked --no-sync python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
node "$study/check_chart.mjs"
```
