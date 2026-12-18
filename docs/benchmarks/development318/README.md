# Drawing coordinate grids with WCSAxes

[Paired timings](REPORT.md) · [H I and Herschel protocol](METHOD.md) ·
[Image grid protocol](GRID.md) · [Parity and limitations](PROOF.md)

In the [Learn Astropy tutorial](https://learn.astropy.org/tutorials/FITS-cubes.html),
a second grid shows equatorial coordinates on a Galactic map. WCSAxes
converts many short arrays to place ticks and draw lines. Wrapping the
original plotting code in `accelerate_wcs_overlays()` lets Rust prepare
those arrays and pack the results. Astropy supplies each rotation matrix
and ERFA still performs the spherical and Cartesian transformations.

## How much time does this save in a plot?

With the original packages the H I tutorial through the velocity plot
took **597 ms**. The six prior scopes took **612 ms**. Adding the new
scope brought the median to **556 ms**, including reading the cube,
making the maps and drawing three figures. The paired speedup was
**1.070×** [1.064, 1.081] over stock and **1.099×** [1.081, 1.105]
over the prior scopes. Drawing and closing the scopes took 238 ms
versus 291 ms for stock.

<picture>
  <source media="(max-width: 640px)" srcset="figures-mobile.svg">
  <img src="figures.svg" alt="Original packages versus Rastropy. H I tutorial 1.07×, first Herschel run 1.02× with no clear gain, revised Herschel run 1.07×.">
</picture>

The six-figure variant uses a separate IRSA Herschel image. A FITS
reader constructed a separate FK5 equinox with the same J2000 value.
Checking the two time components lets Rust handle 185 of 187 calls,
up from 88 in the initial trace. The revised run measured **3.042 s
with stock and 2.851 s with Rastropy**. Each row compares paired
visits on one host. The two Herschel rows used different hosts.

All 140 visits including warmups matched the corresponding host's
selected outputs, warnings, file states and rendered pixels. The
live ESA selection is omitted from both variants. The H I row remains
a partial replay of [one project](../../workflow-timings.md).

## What if I only need the coordinates?

These are FK5 sky positions at the pixel centers of the 350 µm image.
The two implementations process the same batches, with one scope around
each complete group of calls. The larger fields use 4,096 positions
per batch. The last row covers all 5,153,387 pixels. Compare bars within
each row. Each time is a median and each speedup is a median of paired
ratios, so dividing the two displayed times can give a different result.

<picture>
  <source media="(max-width: 640px)" srcset="batches-mobile.svg">
  <img src="batches.svg" alt="WCSAxes transforms in matching batches. 512 positions 24.00×, 48,000 positions 6.88×, 65,536 positions 2.99×, 1,048,576 positions 4.28× and 5,153,387 positions 4.12×.">
</picture>

**If you can combine small batches into one call**, try that first.
For 512 positions a single Astropy call took 1.65 ms, versus 9.14 ms
for 256 accelerated calls and 219 ms for 256 stock calls. At full
size, 1,259 accelerated calls took 390 ms versus 517 ms for one stock
call. Process peak RSS was 345 MiB and 748 MiB respectively. The
grid workers also held earlier cases. Bulk omits concatenation.

<picture>
  <source media="(max-width: 640px)" srcset="bulk-mobile.svg">
  <img src="bulk.svg" alt="A single stock call divided by Rastropy in batches. 512 positions 0.18×, 48,000 positions 1.02×, 65,536 positions 1.33×, 1,048,576 positions 1.37× and 5,153,387 positions 1.33×.">
</picture>

## Use the same Astropy calls

Keep drawing inside the scope. Matplotlib defers work until the canvas is
drawn. Use ordinary degree coordinates, standard frames and the main thread.

```python
import rastropy

# ax is an Astropy WCSAxes with a Galactic projection.
with rastropy.accelerate_wcs_overlays():
    overlay = ax.get_coords_overlay("fk5")
    overlay.grid(color="white", linestyle="dotted")
    ax.figure.canvas.draw()
```

Try the [standalone script](../../../examples/radio_overlay.py) with
the [pinned HI4PI file](https://raw.githubusercontent.com/astropy/astropy-data/b0396162e2c42ac7c28d52665080925b9e1228e5/tutorials/FITS-cubes/reduced_TAN_C14.fits).
Run from the repository root on Linux x86-64 with Rust, uv and curl.

```bash
uv sync --locked --python 3.12.16
uv run --locked --no-sync maturin develop --locked --release
radio=docs/benchmarks/development264/radio
uv sync --locked --project "$radio" --python 3.12.16
export PYTHONPATH="$PWD/src:$PWD" MPLBACKEND=Agg
py="$radio/.venv/bin/python"
out=$(mktemp -d)
curl -fsSL -o "$out/hi.fits" https://raw.githubusercontent.com/astropy/astropy-data/b0396162e2c42ac7c28d52665080925b9e1228e5/tutorials/FITS-cubes/reduced_TAN_C14.fits
echo "010d3ef026fa9c363f1b7c5cb4fe13b91587128f40066af57eac2ec6fbf946a7  $out/hi.fits" | sha256sum -c -
"$py" examples/radio_overlay.py "$out/hi.fits" "$out/original.png"
"$py" -m rastropy --scope wcs-overlays --audit examples/radio_overlay.py "$out/hi.fits" "$out/scoped.png"
cmp "$out/original.png" "$out/scoped.png"
```

The example creates a channel map with a square-root color scale.
Our run produced identical PNG files and 43 native transforms after
two initial reference calls. Both runs also emitted NumPy's runtime
warning about an invalid value in `do_format`. Leave that warning
visible when checking your own results.
