# Astropy and Rastropy on FITS table headers

[Interactive comparison](compare.html) · [Raw timings and intervals](REPORT.md) · [Benchmark design](METHOD.md) · [Proof and limits](PROOF.md)

A FITS table has one set of metadata for each field. When an image reuses
that header, Astropy strips the table structure before inserting the image
dimensions. In the 183-column DR16Q main catalog this removes 374 of 375
cards. [Astropy](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/header.py#L1567-L1617)
updates the positions after each removal. [Rastropy](../../../rust/src/fits_header_copy.rs)
marks the removals, then gives each surviving card its final position once.
Astropy still owns the HDU and file serialization.

## Same image constructor, three configurations

```python
import rastropy as rt
from astropy.io import fits

# image is a 180 × 360 int32 array. table is the catalog's first extension.
original = fits.PrimaryHDU(image, header=table.header)

with rt.accelerate_fits_header_copies():
    copy_only = fits.PrimaryHDU(image, header=table.header)

with rt.accelerate_fits_header_copies(), rt.accelerate_fits_header_edits():
    accelerated = fits.PrimaryHDU(image, header=table.header)
```

Blue shows original **Astropy**. Green, **Copy**, enables the Rust header
copy alone. Red, **Rastropy**, adds the structural edit. The speedup compares
blue with red. Shorter is faster. Each row has its own time scale. The three
rows time increasingly large pieces of work, measured separately.

* `Header.strip()` mutates a fresh header in place. The copy scope has
  no work to do in this row. The edit scope alone can accelerate it.
* `fits.PrimaryHDU(…)` copies a header, strips it and builds an image HDU.
* The [map script](../../../examples/sdss_redshift_maps.py) opens a local
  catalog, counts rows by position and redshift, creates and labels 20
  images and writes all 20 FITS files. It includes scope entry and exit.

## DR16Q main · 750,414 rows, 183 fields

<picture>
  <source media="(max-width: 640px)" srcset="large-mobile.svg">
  <img src="large.svg" alt="DR16Q main with Astropy, Rastropy header copies alone and both optimizations. Header.strip() 8.745 ms vs 0.187 ms, 47.15×. fits.PrimaryHDU(…) 10.047 ms vs 0.853 ms, 11.83×. Catalog → 20 FITS maps 486.474 ms vs 303.176 ms, 1.61×.">
</picture>

On this input, stripping took 8.745 ms with Astropy and 0.187 ms with
Rastropy. One image constructor fell from 10.047 ms to 0.853 ms. The
complete job saved about 183 ms by the difference of its medians.
It still reads the catalog, bins the sky and writes the images.

## DR12Q superset · 546,856 rows, 23 fields

<picture>
  <source media="(max-width: 640px)" srcset="medium-mobile.svg">
  <img src="medium.svg" alt="DR12Q superset with Astropy, Rastropy header copies alone and both optimizations. Header.strip() 0.496 ms vs 0.054 ms, 9.25×. fits.PrimaryHDU(…) 0.899 ms vs 0.338 ms, 2.67×. Catalog → 20 FITS maps 81.771 ms vs 70.933 ms, 1.15×.">
</picture>

Here 27 of the 104 header cards survive. The smaller header leaves less
work to speed up. The full job saved about 11 ms.

## DR16Q superset · 1,440,615 rows, 97 fields

<picture>
  <source media="(max-width: 640px)" srcset="super-mobile.svg">
  <img src="super.svg" alt="DR16Q superset with Astropy, Rastropy header copies alone and both optimizations. Header.strip() 2.045 ms vs 0.125 ms, 16.28×. fits.PrimaryHDU(…) 2.639 ms vs 0.469 ms, 5.73×. Catalog → 20 FITS maps 205.857 ms vs 157.775 ms, 1.30×.">
</picture>

This catalog has the most rows. The main catalog above has the widest
header. Compare times within a row because each catalog ran on its own
host. The [report](REPORT.md) includes the independent stock repeat, the
incremental effect of adding edits to copies and the host for each run.

## Reproduce the measurements

From a clean Linux checkout with uv, Rust, curl and unzip, choose a new
output path. Allow several GB of space per run. The script downloads the
corresponding public SDSS file, checks the byte count and full SHA-256,
builds the release wheel and runs all four interpreters on one logical CPU.

```sh
study=docs/benchmarks/development357
for size in medium large super; do
    bash "$study/measure.sh" "$size" "/tmp/sdss-maps-$size"
done
```

To run the astronomy example directly on a local FITS file, see the
[stock and accelerated commands](../../scripts.md#build-images-from-a-table-header).
To verify the archived timing records without downloading the catalogs, use
a checkout with the two measured commits available. Omit `--git` in shallow
clones that lack that history.

```sh
study=docs/benchmarks/development357
export PYTHONPATH="$PWD/src:$PWD"
uv run --locked --python 3.12 python -B "$study/verify.py" --git
uv run --locked --python 3.12 python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --python 3.12 python -B "$study/charts.py" --check
node "$study/check_chart.mjs"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --python 3.12 pytest -q tests/test_fits_header_edits.py "$study/test_download.py"
```

The [first run](https://github.com/BowangLan/rastropy/actions/runs/50413981636)
completed the medium and large tiers. Its largest transfer timed out before
any timing began. The [retry](https://github.com/BowangLan/rastropy/actions/runs/50563081457)
downloads the same file in bounded ranges. The Git verification compares
the measured sources, including the common runner, example, dependency lock
and Rust code. Only the transfer changed in the launcher.

Each of the 252 visits, including the warmups, verified the serialized
headers and file bytes against the first stock visit for its catalog. The
independent histogram and local checks matched as well. This example uses
public survey data and adds no extra project to the [workflow score](../../workflow-timings.md).
