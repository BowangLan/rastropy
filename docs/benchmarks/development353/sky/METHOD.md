# Sky maps with Astropy WCSAxes

## Workload

Use all 899,259 source positions from the [ZTF DR24 tile](../../development343/METHOD.md)
or evenly spaced subsamples of 16,384 and 131,072 rows including both
endpoints. The [driver](sky.sh) verifies the public Parquet file by SHA-256.
Every input uses the same tangent projection, sky bounds, resolution and style.
Follow the [Astropy scatter overlay](https://docs.astropy.org/en/stable/visualization/wcsaxes/overlays.html)
pattern. Use three distinct timed operations per process.

1. Read three numeric columns into an Astropy Table, select the sample,
   build SkyCoord and WCS, scatter using `scatter_coord`, place a legend
   with explicit `loc="best"` and encode a PNG in memory. Include scope
   setup and exit. This is the primary job.
2. Recompute the legend extent on the completed figure, in a fresh scope.
3. Count points in each of ten overlapping rectangles on prepared display
   coordinates. Time only those calls inside an open scope. Average over
   32, 4 or 1 repetitions respectively and report one set of ten counts.

Operations two and three are additional diagnostics. The full draw already
includes its own legend placement. Loading Python, module imports, downloading,
creating display inputs for operation three, recording checksums and saving
images are outside the clocks. Disable cyclic GC during the operations.
Report median wall time, process CPU time and highest process RSS through
observation. No added project votes.

## Checks

Use the locked Matplotlib 3.11.2 stack with PyArrow 23.0.0 and one logical
CPU per size. Use a fresh interpreter per visit. Two arms run unmodified
Astropy and Matplotlib, the third enables only the plotting scope in
the same Rust build as the Kepler-69 study. Require identical PNG,
RGBA, input, transformed point and mask hashes. Also compare all ten
counts, data limits, legend bounds, stale flags and warning sequences.
Require restoration and count both Rust tests and packed offsets
during warmup. Do not suppress the stock WCSAxes formatting warnings.

Run one unscored warmup per arm followed by two shuffled blocks of all
six orders, each arm appearing four times per position. Record all visits.
Report medians of the twelve paired stock/repeat and stock/current ratios.
Resample entire rounds using NumPy default_rng(3532026), 10,000 draws,
2.5 and 97.5 percentiles. Withhold the speed claim if the stock repeat
interval extends outside 0.95 to 1.05. A gain needs a median above 1.05
and a lower bound above one. A loss needs a median below 0.95 and an
upper bound below one. A matching image alone cannot establish a gain.
