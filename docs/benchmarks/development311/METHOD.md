# M17 with repeated full pixel grids

## Data and outcome

Run the selected [Reproject 0.21.0 guide](https://github.com/astropy/reproject/blob/642008f8454b7dc93a494b07650ea571b086d18a/docs/mosaicking.rst#L17-L305)
on eight 2MASS exposures of the Omega Nebula. Retain the
[original input manifest](../development269/inputs.json), [data credits](../development269/README.md)
and [scientific observer](../../../benchmarks/m17.py). Verify the original
guide, FITS files and cached SIA and name-resolution responses by size and
SHA-256. The prepared files preserve the original service responses.
No live queries or downloads enter a timing.

The primary outcome is wall time for the complete eight-tile guide.
Include scope entry and exit, cached file reads, target WCS construction,
all three mosaics, background matching and the three rendered plot
products. Exclude interpreter launch, imports done by the harness, setup
of the temporary cache and checking results after the run. As in the
[original replay](../development285/run.py), disable cyclic GC inside the clock.

Medium and large run the same two-pass reduction on the first two or
four tiles. They include reading the images, resolving M17, choosing
the celestial WCS, a plain mosaic and a background-matched mosaic.
Only the complete eight-tile example has project weight. The final
background-matched pass is a secondary outcome nested in each full
measurement. It includes the coadd and uses previously seen grids.
Never add this time to the total. The stage in the middle of the
eight-tile example includes plot setup and has no separate decision.

## Controls

Build release wheels at [the previous commit](https://github.com/BowangLan/rastropy/tree/40165eecdaeeae1048e06edaa0ce46b1e8dc512b)
and the measured revision on the same runner. Restrict package changes
to the two WCS adapters and the two WCS Rust modules. Both wheels use
the WCS header and pixel mapping scopes with one worker and the same
256 MiB mapping budget. Both interpolate the current image. The candidate
can use interleaved cached coordinates directly. Neither stock process
imports Rastropy. Use the [same uv lock](../development269/consumer/uv.lock),
one logical CPU, one numerical thread and a fresh process per arm and visit.

Run one unscored validation round with tracing in both accelerated arms.
Require the existing scientific digests including shapes, array types where
observed, pixel bytes, WCS headers, plots, streams, warnings, requests
and final random state. Check dispatch, retained bytes, patched functions
and CPU affinity. Require one projection per tile, one sample per pass
and tile, and direct sampling for every repeated grid in the new arm.
Any disagreement terminates that job. No replacement trials or exclusions.

## Analysis

Run two balanced four-round blocks with the [existing schedule](../development275/schedule.py)
and seed 2752026. Within each of eight rounds compute stock / repeat stock,
stock / current and previous / current. Report their medians and 95%
percentile intervals for the median, taking 10,000 draws of eight whole
rounds with NumPy default_rng seed 3112026. Report median wall and process
CPU times and highest measured-process RSS, including setup. Each tier
uses its own host and controls. Do not pool timings across hosts.

For each outcome require the stock repeat interval inside [0.95, 1.05].
If this fails, neither speed comparison qualifies. Require median above
1.05 and lower bound above one for a gain. A regression requires median
below 1/1.05 and upper bound below one. Otherwise report an inconclusive
result. The project goal requires a lower limit of at least 100 on the
complete guide against stock with a stable control. Intervals reflect
variation in these eight rounds without multiple-comparison adjustment.
