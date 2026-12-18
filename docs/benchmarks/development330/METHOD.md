# Solar axis rotations and the complete SunPy example

## Primary outcome

Time the [unmodified SunPy differential rotation gallery](https://github.com/sunpy/sunpy/blob/b97a28db6e47fbc38369fb49b59162fb7e310aee/examples/differential_rotation/reprojected_map.py).
Use the [SDO/AIA 171 Å observation](https://github.com/sunpy/data/blob/a10fdd852270aa6d8c990956bee34df532114836/sunpy/v1/AIA20110607_063302_0171_lowres.fits)
from 7 June 2011, courtesy of NASA/SDO and the AIA science team. This
revisits the [selected solar workflow](../../workflow-mix.md#solar-differential-rotation)
on a single logical CPU. It retains the original weight. The hypothesis
is that avoiding
unnecessary arithmetic for axis changes, packed storage and missing
solar coordinates can reduce the full elapsed time. Compare against
both stock Astropy and the baseline before this study.

The [observer](../development279/worker.py) checks SHA-256 for both
inputs. Start the gallery clock after importing dependencies, compiling
the 28 statements and installing the local sample. Include scope entry,
opening the FITS file, both coordinate contexts, two reprojections, drawing
both figures and scope exit. Exclude downloads, the interpreter launch
and post-run verification. The additional checks after each statement
and dispatch tracing run only during the unscored preflight.

## Secondary outcomes

Prepare 1,024², 2,048² and 4,096² positions on the same map using stock
SunPy in a separate process. Within a pixel use the centers of a regular
k by k grid, for k equal to 1, 2 and 4 respectively. In strips of up to
2²⁰ positions, convert pixels to the sky, intersect lines of sight with
the solar surface and permute the Cartesian axes as in
[SunPy's HPC to HCC transformation](https://github.com/sunpy/sunpy/blob/b97a28db6e47fbc38369fb49b59162fb7e310aee/sunpy/coordinates/_transformations.py#L467-L495).
Keep missing positions outside the disk. An entirely off-disk strip may
produce a warning during preparation. Save the vectors in meters and
the observer radius as a hexadecimal binary64 value.

After the gallery in each worker, visit the three grids in increasing
size. Read and hash all input bytes before starting each clock. Measure
a sequence of four public calls in a single geometry scope. Restore
the helioprojective axis convention, compute the line-of-sight range
and independently reconstruct the Cartesian coordinates via spherical
angles. This reverses the axis change in preparation. It does not move
the origin or add resolution to the observation.

```python
rotated = points.transform(matrix)
distance = rotated.norm()
sky = SphericalRepresentation.from_cartesian(rotated)
result = sky.to_cartesian()
```

Time each method within the scope and the full sequence including
scope entry, clock reads and exit. Keep all results alive. Record
process high-water memory at the end of the sequence for all four
methods. Exclude verification and preparation. These timings are
diagnostics. None count as extra projects.

## Comparison and checks

Use the [locked environment](../development279/consumer/uv.lock), one
CPU and one thread per numerical library. Each visit launches a fresh
interpreter. The two stock interpreters never import Rastropy. Build
the [previous revision](https://github.com/BowangLan/rastropy/tree/0e3b5fdaf49ce10928a1bfd975ee4d43c3348268)
and current wheels in release mode with the same toolchain. Both use
`accelerate_geometry(workers=1)` for the gallery. For the grid tests
the same scope inherits one worker from the environment.

All arms must match the first stock observations on this host.
Compare the three map arrays, masks, metadata, WCS, figure pixels,
axes, times, names and warning sequences. Compare all 28 checkpoints
in preflight. Check context and binding restoration. Check the gallery
norm count and trace all four operations on each grid, including the
longitude wrap inside the spherical conversion.
Require dispatch to follow the corresponding implementation below. Compare SHA-256 over every
output array including intermediate results with the first stock run.
Require the independently computed distances to agree byte for byte,
the count of visible points to stay fixed, units and Cartesian cache
layout to match the fixture, no input changes and no grid warnings.
Time rows only enter the analysis after every round passes.

Run an unscored preflight in stock, repeat stock, previous and current
order. Then run two blocks of four balanced orders with the
[shared schedule](../development275/schedule.py) and seed 2752026.
No outlier removal or replacement trials. Report median wall and CPU
times and maximum process RSS through each case. RSS includes earlier
work. For each endpoint, divide wall times within rounds for stock
over repeat, stock over current and previous over current. Bootstrap
the medians using 10,000 draws of eight complete rounds, with NumPy
default_rng seed 3302026 and 2.5th and 97.5th percentiles. Require the
stock repeat interval inside [0.95, 1.05]. Otherwise withhold both
performance judgments. Require median above 1.05 and lower limit above
one for a gain, median below 1/1.05 and upper limit below one for a
regression. A 100× claim needs a lower limit of at least 100. All
other changes are inconclusive. These intervals address one runner
and omit corrections for multiple comparisons.


## Correction declared before the second run

In the [initial campaign](INITIAL.md) the largest packed norm took
122.92 ms in Rust and 41.40 ms with stock Astropy. The stock repeat
passed. The other two grid sizes also had higher median times on this
method but their controls failed. All new geometry paths had passed
the correctness checks. Rust handled 22 large norms in the gallery.

The second build leaves packed norms with Astropy, which already reads
the cache directly. The remaining 11 large norms with separate components
stay in Rust. Require these routes during the preflight, including one
delegated norm per prepared grid. All other dispatch requirements,
the observations, size tiers, eight rounds, analysis and control
thresholds stay fixed. Both campaigns use the same pre-study baseline
for the previous build. Retain the first run as a separate report.
Use the corrected run for the new charts, including slow and noisy
cases. No cross-host speed ratios or additional project votes.
