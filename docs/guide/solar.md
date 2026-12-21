# Solar coordinates with SunPy

[Rastropy](../../README.md) · [All guides](README.md) · [Time these calls locally](../benchmarks.md#make-a-local-comparison)

- [Project a grid on a solar image](#project-a-grid-on-a-solar-image)
- [How fast are solar coordinate methods?](#how-fast-are-solar-coordinate-methods)
- [Drawing a second coordinate grid](#drawing-a-second-coordinate-grid)

## Project a grid on a solar image

For solar images and coordinate cubes, keep your existing Astropy imports
and run `uv run python -m rastropy --scope geometry --audit script.py`.
The [geometry scope](../solar-geometry.md) handles eligible conversions,
rotations, translations, longitude wrapping, norms, dot products and cross products.

### How fast are solar coordinate methods?

**SunPy’s full example took 8.28 s with Astropy and 5.24 s with
Rastropy** on one CPU. The biggest saving on the prepared grid came
from converting Cartesian positions to angles and distances. That
call fell from 2.18 s to 396 ms, a **5.50× speedup**.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development330/sunpy-mobile.svg">
  <img src="../benchmarks/development330/sunpy.svg" alt="Speed over Astropy on one CPU. SunPy reprojection 1.58×. Four calls in one scope 3.27×. points.transform(matrix) 1.11×. rotated.norm() 1.00×. S.from_cartesian(rotated) 5.50×. sky.to_cartesian() 1.21×.">
</picture>

The first row includes the FITS read, both reprojections and both plots.
The remaining rows time a separate calculation on 16,777,216 positions
sampled from the same SDO/AIA image. The combined row includes the four
calls below it. Rust handles rotation and both conversions. Astropy
computes the norm directly from its packed coordinate array.
`S` stands for Astropy’s `SphericalRepresentation`.

[Compare all three grid sizes](../benchmarks/development330/README.md) ·
[Download the offline solar chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development330/compare.html)

<details>
<summary>Earlier benchmark for adding the observer position</summary>

**In the earlier origin shift study, reprojection took 6.25 s with Astropy and 4.25 s with
Rastropy** on one CPU. The first row includes reading the AIA image,
both reprojections and both plots. The other rows time one Astropy
operation on positions sampled from that image. Rust adds the observer
position and writes the three output arrays directly.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development310/solar-mobile.svg">
  <img src="../benchmarks/development310/solar.svg" alt="SunPy on one CPU. The full example ran 1.47× as fast. Adding the observer position had unstable stock timings at 1 million positions and ran 1.27× and 1.31× as fast at 4 and 17 million positions.">
</picture>

The [solar benchmark](../benchmarks/development310/README.md) also
compares the previous Rastropy build. Adding Rust translations alone
showed no clear improvement to the whole example. An [earlier study](../benchmarks/development279/README.md)
tested up to four workers and found some differences between hosts
in Astropy's viewing angles and warnings.

</details>

The same geometry scope handles [angular offsets](../coordinates.md#angular-offsets)
from a field center or between matched catalogs. In a
[ZTF study](../benchmarks/development307/README.md) of up to 4,339,839
objects, prepared matched offsets ran **2.45×** and **2.11×** faster on
the two smaller samples. The largest sample had an unstable control for
that operation. In that earlier build, only the medium sample cleared
the 5% improvement threshold for the full calculation.

The geometry scope now also handles [first-time neighbor searches](../sky-search.md#first-match-on-large-catalogs).
In the [follow-up benchmark](../benchmarks/development308/README.md),
the full calculation including catalog construction, matching, selection
and offsets ran **1.45× to 1.51×** as fast as stock across all three cuts.
SciPy retains the public tree and resolves close ties. No cached-query
gain over stock met the same rule.

The [Fermi LAT study](../benchmarks/development276/README.md) checked
624 table copies across three sizes up to 3,776,789 events. All passed
the state and isolation checks. **All 12 speed comparisons were
inconclusive** because repeated stock timings varied too much.
The same Rust scope preserved selected science at all 19 checkpoints of
a Gammapy Crab analysis. Generated names, timestamps and related
checksums differed. See the [copy contract](../metadata-copies.md)
for the assumptions and the limits of the solver and graph tests.

### Drawing a second coordinate grid

For WCSAxes, keep `ax.get_coords_overlay("fk5")` and the canvas draw
inside `with rastropy.accelerate_wcs_overlays():`. The
[radio example](../../examples/radio_overlay.py) uses the same plotting code
in both runs. [Run it with uv](../benchmarks/development318/README.md#use-the-same-astropy-calls)
and compare the two PNG files.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development318/batches-mobile.svg">
  <img src="../benchmarks/development318/batches.svg" alt="Matching FK5 to Galactic batches with and without accelerate_wcs_overlays. 512 positions 24.00×, 48,000 positions 6.88×, 65,536 positions 2.99×, 1,048,576 positions 4.28× and 5,153,387 positions 4.12×.">
</picture>

These bars time **coordinate transforms only**. If you can combine
small batches, [one stock call](../benchmarks/development318/README.md#what-if-i-only-need-the-coordinates)
can be faster. For all 5,153,387 positions, one Astropy call took
517 ms, Astropy in batches took 1,606 ms and Rastropy in batches
took 390 ms. The [H I tutorial through the velocity plot](../benchmarks/development318/REPORT.md)
went from 597 ms to 556 ms with rendering included.
