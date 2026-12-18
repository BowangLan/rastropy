# Solar coordinates with Astropy and Rastropy

The complete [SunPy example](https://docs.sunpy.org/en/stable/generated/gallery/differential_rotation/reprojected_map.html)
took **8.28 s with Astropy and 5.24 s with Rastropy** on one CPU. The
paired speedup was 1.583× with a 95% interval of 1.567–1.600×. The
previous build took 5.36 s on the same runner. The 1.014× change from
that build fell below the study’s 5% threshold for a meaningful gain.
The benchmark used Astropy 7.2.4 and SunPy 8.0.1.

[Full results and uncertainty](REPORT.md) · [Protocol](METHOD.md) ·
[Parity and limits](PROOF.md) · [Raw clocks](measurements.json) ·
[Download interactive charts](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development330/compare.html)

## What changes for an Astropy user?

Here `points` is a CartesianRepresentation with components stored along
the last dimension. The matrix follows SunPy’s helioprojective convention.
The first call runs in stock Astropy. The four calls inside the scope were
timed both with the scope and without it.

```python
from astropy.coordinates import SphericalRepresentation as S
import rastropy

original = points.transform(matrix)
with rastropy.accelerate_geometry(workers=1):
    rotated = points.transform(matrix)
    distance = rotated.norm()
    sky = S.from_cartesian(rotated)
    result = sky.to_cartesian()
```

| Operation | Astropy 7.2.4 | Inside the Rastropy scope |
|---|---|---|
| `points.transform(matrix)` | [Multiply the matrix by each vector](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/representation/cartesian.py#L155-L201) | [Reorder components and change signs](../../../rust/src/geometry.rs#L113) when the matrix permits it |
| `rotated.norm()` | [Compute lengths directly from packed xyz](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/representation/cartesian.py#L217-L232) | [Keep the Astropy call](../../../src/rastropy/_geometry.py#L224) for this layout |
| `S.from_cartesian(rotated)` | [Convert xyz to angles and distance](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/representation/spherical.py#L569-L579) | [Skip angle calculations](../../../rust/src/geometry.rs#L763) when all three components are missing |
| `sky.to_cartesian()` | [Convert angles and distance to xyz](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/representation/spherical.py#L557-L568) | [Skip trigonometry](../../../rust/src/geometry.rs#L701) when the distance is missing |

<picture>
  <source media="(max-width: 640px)" srcset="sunpy-mobile.svg">
  <img src="sunpy.svg" alt="Astropy versus Rastropy on one CPU. SunPy reprojection 1.58×. Four calls in one scope 3.27×. points.transform(matrix) 1.11×. rotated.norm() 1.00×. S.from_cartesian(rotated) 5.50×. sky.to_cartesian() 1.21×.">
</picture>

The top row is the whole SunPy example. The next five rows show the
largest grid, first as one sequence including scope overhead and then
one method at a time. Each method names the backend that ran inside
the scope. The initial Rust norm took 122.92 ms on this grid, while
stock Astropy took 41.40 ms on the same host. The corrected version
delegates this packed layout to Astropy. See the [initial study](INITIAL.md)
for the regression and all three grid sizes. Compare timings only
within a single campaign.
A dash means the two stock measurements varied too much to report a
speedup. Each pair of bars has its own linear scale.

## How does the sequence scale?

<picture>
  <source media="(max-width: 640px)" srcset="grids-mobile.svg">
  <img src="grids.svg" alt="Speed over stock Astropy. 1,048,576 positions 3.26×. 4,194,304 positions 3.24×. 16,777,216 positions 3.27×.">
</picture>

Each larger grid samples more points per pixel from the same 1,024²
image. The 4,096² grid includes 7,782,281 lines of sight intersecting
the solar surface. The rest retain missing distances. None of these
three grids adds an independent project to the workflow count.

At 16.8 million positions, converting Cartesian vectors into angles and
distances took 2,181 ms with Astropy and 396 ms in the scope. The full
sequence fell from 2,661 ms to 815 ms. Compared with the previous build
the sequence ran 1.166× as fast, with a 95% interval of 1.161–1.171×.

The corrected packed norm took 65.99 ms in the original call and
65.85 ms within the scope. Both use Astropy. Their paired ratio of
1.004× falls below the 5% threshold. At 1,048,576 positions the
repeat tests for rotation and norm were noisy. We withhold both
speedups. All three combined timings passed their stock repeat checks.

## Reproduce

Use a full Linux checkout containing the [measured revision](https://github.com/BowangLan/rastropy/tree/ea177b864c163778e72b8c7640292f7f79ff7474)
and the pre-study baseline `0e3b5fd`. From that revision, run the following command with
a fresh output directory. It builds two Rust wheels and downloads the
pinned example and observation. The single-CPU benchmark includes 36
fresh Python processes. Use a machine with memory for several 384 MiB
arrays and intermediate results.

```sh
bash docs/benchmarks/development330/measure.sh benchmark-results/sunpy-axes
```

To check the published numbers offline after installing the locked
dependencies, run these commands from the current repository root.

```sh
export PYTHONPATH="$PWD"
study=docs/benchmarks/development330
uv run --locked --no-sync python -B "$study/verify.py" --git
uv run --locked --no-sync python -B "$study/analysis.py" --initial | cmp - "$study/INITIAL.md"
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B -m scripts.solar_charts --check
```

The verifier checks the public build identities, schedule and raw
outputs, exercises deliberate corruptions and recomputes each paired
median using exact fractions. It counts all 8⁸ ordered bootstrap
samples through their rank multiplicities. Each reported percentile
must agree with the exact distribution to within one percentage point
of cumulative probability, allowing for jumps at tied values.
