# WCSAxes overlays in radio maps

## What will be measured

Follow the [Learn Astropy H I notebook](https://github.com/astropy-learn/tutorial--FITS-cubes/blob/f42be619c11c1271fd767eca1a515917e4b01615/FITS-cubes.ipynb)
using the [established replay](../development264/radio/replay.py),
[locked packages](../development264/radio/uv.lock) and
[previous measurement boundary](../development300/METHOD.md).
The following cases have separate jobs and are never pooled.

* `tutorial` reads the original reduced HI4PI data (10,125,000 voxels).
  It includes two quicklooks, coordinate transformations, velocity and
  spatial cuts, two moments, column density and all three rendered
  figures through the position–velocity diagram. This stops short of
  the live ESA query. Keep its partial status in the project ledger.
* `hhli` repeats the first part and continues with a verified local
  [IRSA Herschel image](https://irsa.ipac.caltech.edu/data/Herschel/HHLI/images/01m/SpireParallel/0110m7303_1342198565_SpireParallel_L25_PMP350_SPG14.0.fits).
  This adds 5,153,387 pixels, contours, reprojection and three more figures.
  It uses the [documented substitution](../development264/radio/README.md)
  for the ESA selection. It cannot qualify as a complete original replay.

## Design fixed before the runs

Use Python 3.12.16, Astropy 7.2.4, NumPy 2.5.5, pyerfa 2.0.1.5,
Matplotlib 3.10.9 and spectral-cube 0.7.0. Pin one logical CPU with
one numerical thread. Use a fresh interpreter per visit and the
same release wheel for both accelerated configurations on each host.

| Arm | Configuration |
|---|---|
| stock | Original packages with no Rastropy import |
| control | Independent repeat of stock |
| previous | FITS, geometry, quantity collection, spectral units, frame copies and cube moments |
| current | All six scopes plus `accelerate_wcs_overlays()` |

First run one unscored visit per arm with dispatch tracing in the
accelerated processes. Then time 16 paired rounds for H I and eight
for H I with Herschel. Use the [balanced four-arm schedule](../development275/schedule.py)
in blocks of four. Include scope entry, local FITS I/O, analysis,
drawing all figures with Agg and scope exit. Exclude interpreter
startup, input verification, preparation imports, compilation of
notebook cells and post-run comparisons. Record process high-water
RSS. Exclude no timed outliers. Retain failures.

Each visit must match its own host's first stock record, including the
array and mask digests, WCS headers, captured output, warnings, RGBA
buffers, file closure and the mapped-image alias where applicable.
Require the original bindings on exit and real native overlay dispatch
in the traced current visit.

Use medians of elapsed seconds and medians of paired within-round
ratios. Report 95% percentile intervals from 10,000 bootstrap resamples
of whole rounds using NumPy seed 3182026. For each timing boundary,
require the stock / control interval inside [0.95, 1.05]. A gain needs
a ratio above 1.05 and a lower bound above 1. A regression needs a ratio
below 1/1.05 and an upper bound below 1. Otherwise report inconclusive.
For unstable controls withhold the speed verdict. Compare both stock
and previous with current. Only a full, qualified workflow with a
lower bound at least 100 could count toward the project goal.

## Run it

From a clean checkout on Linux with Rust, uv, curl and unzip, use
`bash docs/benchmarks/development318/measure.sh tutorial "$(mktemp -d)"`.
Use `hhli` in a different output directory for the extended replay.
The [workflow](../../../.github/workflows/wcs-overlays.yml) records
the command, checksum and compressed raw JSON.
