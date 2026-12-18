# Colors in a real sky mosaic

Use the [M17 guide, input hashes and schedule](../development352/METHOD.md)
with [one job per size](../../../.github/workflows/m17-colors.yml). Preserve
all warmups, clocks and controls. Use the same four fresh processes per
round and eight scored rounds per size. Both stock arms keep Astropy,
Reproject and Matplotlib unchanged and never import Rastropy. Compare
two configurations of the same release wheel on the same logical CPU.

## Complete guide

The primary clock covers the original eight-tile guide, including local
file access, three coadds, all three file exports, scope entry and exit.
Previous enables WCS headers, interpolation, bounded return checks and
a 256 MiB mapping cache on one worker. Current adds only
`accelerate_image_rendering(fused=True)`. Require all the existing checks
of arrays, headers, random state, requests, warnings, streams and encoded
files. Compare the summed PNG, SVG and PDF save times and the first and
last coadds as nested secondary clocks. Require two ordinary Rust palette
calls and 16 fused conversions in the current audit. The two- and four-tile
jobs run the two-pass reductions without exporting figures. These compare
scope overhead in the absence of eligible images. Only the eight-tile
guide can contribute one vote to the ten-project comparison.

## Separate method

After checking the scientific record, keep the first coadd for one extra
`Colorizer.to_rgba(image)` call. Use the same 600 to 800 limits and viridis
palette with 1,025,430, 2,075,543 or 3,961,800 binary64 samples. Prepare
the palette before timing. Include context entry and exit. Previous uses
the existing Rust palette lookup with Matplotlib normalization. Current
fuses those steps in Rust. Require the expected counts in all traced
warmups, identical four-channel output bytes across every visit, native
layout, unmodified input, restored bindings and no warnings. This
independent method clock adds no time to the guide.

## Decision rule

For every clock use the previous study's paired medians, 10,000 bootstrap
draws with seed 3112026, 95% intervals and sensitivity check over all
eight-to-the-eighth resamples. Withhold claims when the stock repeat
interval extends outside 0.95–1.05. A gain requires a median above 1.05
and lower bound above 1. A loss requires a median below 1/1.05 and upper
bound below 1. Require a lower bound of 100 for the project target.
Report the maximum worker RSS through guide validation separately from
the process peak after the extra color test. Keep all rounds without
outlier filtering or replacement trials.
