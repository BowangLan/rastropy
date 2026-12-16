# Measuring spherical geometry in solar imaging

## Questions and inputs

How much time do component arrays and parallel coordinate conversions
save in [SunPy's differential rotation example](https://docs.sunpy.org/en/stable/generated/gallery/differential_rotation/reprojected_map.html)?
The primary endpoint is the complete example. A separate calculation
measures viewing angles at increasing sampling density on the same
observed disk. Only the original example belongs to the
[ten-project selection](../../workflow-mix.md#practical-workflow-families).

Both tasks use the 7 June 2011 [SDO/AIA 171 Å sample](https://github.com/sunpy/data/blob/a10fdd852270aa6d8c990956bee34df532114836/sunpy/v1/AIA20110607_063302_0171_lowres.fits)
courtesy of NASA/SDO and the AIA science team. The image is 1,024 pixels
square. The [worker](worker.py) checks the SHA-256 of the 973,440-byte
file and the [upstream example](https://github.com/sunpy/sunpy/blob/b97a28db6e47fbc38369fb49b59162fb7e310aee/examples/differential_rotation/reprojected_map.py)
before and after executing it. The source statements run in order with
Astropy downloads disabled, the sample preinstalled and Matplotlib using
Agg. Input downloads, interpreter startup, dependency imports by the
driver and compilation of the example are outside the clock.

## Endpoints

* The example includes reading the FITS map, defining a frame five days
  later, both reprojections, both coordinate contexts, all plotting and
  drawing both canvases. The comparison covers arrays, masks, metadata,
  two-part times, WCS, figures and axes, warnings, namespaces, restoration
  of selected methods, frame bindings and context variables. The first
  five processes also capture the visible names, warning count changes and
  available maps after each of the 28 statements.
* [SunPy's heliocentric angle](https://docs.sunpy.org/en/stable/generated/api/sunpy.coordinates.utils.get_heliocentric_angle.html)
  gives the angle between the local solar vertical and the observer's
  line of sight. Compute μ, the cosine of that angle, over the image.
  Evaluate a regular k by k subgrid per observed pixel. Along either
  axis the centers have pixel coordinates `(i+0.5)/k − 0.5`. Store the
  mean of the finite cosines within each pixel and the count contributing
  to it. Pixels with no visible sample have NaN means. No spherical screen
  is active for this calculation. Fully off-disk strips can emit warnings.
  The clock includes grid construction, pixel-to-world conversion,
  transformation, trigonometry and aggregation. It excludes initial
  loading of the source map. The source map is reused in increasing
  sampling order within each process. This is a derived geometry map,
  with no inference of additional observational detail.

| Grid | k | Coordinate evaluations | Strips |
|---|---:|---:|---:|
| Medium | 1 | 1,048,576 | 1 |
| Large | 2 | 4,194,304 | 4 |
| Super | 4 | 16,777,216 | 16 |

All clocks include scope entry and restoration. Checkpointing,
serialization and output comparisons occur outside scored intervals.
The peak RSS after a case includes the process high water mark from
earlier cases. Record CPU time alongside wall time to show the work
of extra threads.

## Controls and decisions

Before timing, compare five fresh processes. Two run stock Astropy,
one runs the previous [81c16b7](https://github.com/BowangLan/rastropy/commit/81c16b7b3eea068b66b1108ed51bedec9fccdeb8)
release build, one runs the new code serially and one requests four
geometry workers. The last arm uses at most the available CPU count.
All five receive the same affinity and one-thread BLAS, OpenMP,
NumExpr and Rayon settings. Explicit geometry worker limits apply
independently. The two Rust builds use the same compiler. Only the
correctness run collects dispatch traces. Every process must match
the reference observations in its round and the initial stock record.

The [schedule](run.py) uses ten measured rounds, seed 2792026, and
a balanced Williams design. Each role appears twice in each position
and each ordered pair of distinct roles occurs twice in adjacent slots.
Each process runs the same cases in order, beginning with the complete
example. Retain every round. The unit of resampling is the full round.

For each endpoint, report the median paired wall-time ratios of stock
to control, stock to each new configuration, previous to new parallel,
and new serial to new parallel. Compute 95% intervals from the 2.5th
and 97.5th percentiles of 10,000 bootstrap medians, using NumPy default_rng
seed 2792026. Score an endpoint only if the stock/control interval
falls wholly inside [0.95, 1.05]. A gain requires a median above 1.05
and a lower limit above 1. A regression requires a median below 1/1.05
and an upper limit below 1. Only a lower limit of at least 100 can
support a 100× timing claim. Report all other results as inconclusive.
These small samples do not measure host-to-host variation or address
multiplicity. Extra cores can reduce latency while increasing CPU time.
No result by itself establishes universal parity.

## Reproduction

On Linux with a full Git clone, uv, Rust, curl and unzip, use a new
output directory. The [launcher](replay.sh) builds release wheels and
uses the [locked SunPy environment](consumer/pyproject.toml). For a
smaller run, append case names in the order shown to the command.

```sh
study=docs/benchmarks/development279
out=$(mktemp -d)
bash "$study/replay.sh" "$out" gallery medium large super
```

The launcher downloads the two public inputs when absent. To work
offline after caching dependencies, place the source in
`$out/inputs/example.py` and the observed sample under its original
filename beside it. Keep the output folder for auditing. Each completed
round updates `measurements.json`. Partial runs cannot pass the full
archive verifier.
