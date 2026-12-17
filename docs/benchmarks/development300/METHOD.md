# HI4PI observation and timing plan

## Scientific boundary

Follow the [Learn Astropy FITS cubes tutorial](https://learn.astropy.org/tutorials/FITS-cubes.html)
using the [pinned notebook](https://github.com/astropy-learn/tutorial--FITS-cubes/blob/f42be619c11c1271fd767eca1a515917e4b01615/FITS-cubes.ipynb).
The input is a reduced [HI4PI](https://doi.org/10.1051/0004-6361/201629178)
cube. Reuse the [original replay](../development264/radio/replay.py),
its three input hashes and the [locked consumer](../development264/radio/uv.lock).
Keep the [documented deviations](../development264/radio/README.md).
The original ESA query and selection are outside both timed variants.

* `tutorial` executes the H I analysis through the position–velocity plot.
  It includes both quicklooks, the spatial cut, the spectral slab, the
  two moments, column density and three rendered figures. Use the local
  verified FITS file in place of the download.
* `hhli` starts with that analysis and continues through cell 53 using
  the IRSA HHLI 350 μm product for observation 1342198565. This differs
  from the first ESA result. It includes six figures and reprojection.
  Keep the original check for shared pixels and file closure.

Compile the cells and import the tutorial dependencies before timing.
Use fresh interpreters with the Agg renderer. Time the original replay
from scope entry through FITS I/O, execution, rendering and scope exit.
Exclude downloads, interpreter startup, the initial imports, checksums
and the post-run observations. Keep defaults for the existing five
accelerators. The four arms are original, repeat original, those five
scopes alone and the five plus the new cube scope. The two accelerated
arms load the same binary. Use the [existing balanced schedule](../development275/schedule.py)
with two blocks of four measured rounds and seed 2752026.

## Production of three moment maps

Run a separate experiment using the [public moment methods](https://spectral-cube.readthedocs.io/en/latest/moments.html)
to obtain integrated intensity, velocity centroid and line width.
Start a new scope for each strategy. Read the full FITS cube, close
the file, select the requested volume, convert to km/s, then call
`moment0`, `moment1` and `linewidth_sigma` in that order. The last
call includes the second central moment and square root. Record the
inner clock around these three calls together and the complete wall
and process CPU clocks including reading, selection and scope entry
and exit. Measure peak process RSS through all three strategies and
their observations. No plots or output files enter this experiment.

| Selection | Channels × rows × columns | Voxels |
|---|---:|---:|
| Medium, tutorial spatial cut and velocity slab | 226 × 38 × 57 | 489,516 |
| Large, same velocity slab over the field | 226 × 150 × 150 | 5,085,000 |
| Super, full available observation | 450 × 150 × 150 | 10,125,000 |

The spatial selection uses Galactic longitude from 306° to 295° and
latitude from −46° to −40°. The velocity range is −300 to 300 km/s.
Use `auto`, `slice`, then `ray` in every interpreter. At these sizes
automatic selection uses the cube method. Earlier calls can warm file
pages and cached imports. Compare each method with its own original.
Do not use cross-method differences as causal evidence. Each size
uses original, repeat original and just the new scope, in all six
orders twice, shuffled with Python seed 3002026.

## Conditions for reporting

Use one CPU per process and single-thread BLAS, OpenMP and Rayon.
Run each task in a separate job. All comparisons are within a job.
First run every arm once as an unscored validation round, collecting
dispatch on the accelerated arms only. Require both tutorial reductions
or all three map reductions in Rust and restoration of all three hooks.
Disable tracing for every measured visit. Record the baseline and match
all visits within each case against it. Include result bytes, layouts,
units, WCS headers, metadata, validity masks, cache entries, WCS validation
and warnings for the map comparison. The tutorial uses the existing
observer including plot buffers, print output, warning categories and text.
Keep partial records on failure. No time-based exclusions or automatic
reruns. SHA-256 is used for compact comparison.

Compute medians of paired wall-time ratios. Bootstrap whole paired rounds
10,000 times with NumPy's default generator seeded with 3002026. Use the
2.5th and 97.5th percentiles of those medians. Each reported clock
requires the entire stock / repeat stock interval within [0.95, 1.05].
Otherwise the comparison is inconclusive. With stable controls, classify
a gain if the median exceeds 1.05 and the lower limit exceeds one. Classify
a regression if the median is below 1/1.05 and the upper limit is below
one. Require a lower limit of at least 100 to report a 100× result.
These intervals assume exchangeable rounds. They do not quantify variation
among telescopes or machines. The two adaptations, overlapping sizes,
different algorithms and nested clocks add no independent project votes.
