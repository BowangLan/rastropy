# Coordinates, units and sky projections

[Rastropy](../../README.md) · [All guides](README.md) · [Time these calls locally](../benchmarks.md#make-a-local-comparison)

- [How fast is SkyCoord with two Python lists?](#how-fast-is-skycoord-with-two-python-lists)
- [How much faster are Earth-fixed positions?](#how-much-faster-are-earth-fixed-positions)
- [Which change speeds up the Fermi job?](#which-change-speeds-up-the-fermi-job)
- [How fast is moving Gaia positions to a new epoch?](#how-fast-is-moving-gaia-positions-to-a-new-epoch)
- [How fast is collecting positions with units?](#how-fast-is-collecting-positions-with-units)
- [What if I already have a list?](#what-if-i-already-have-a-list)
- [How fast is SkyCoord on text?](#how-fast-is-skycoord-on-text)
- [World coordinate systems](#world-coordinate-systems)
- [How fast are sky axes and projected pixel sizes?](#how-fast-are-sky-axes-and-projected-pixel-sizes)
- [How fast is copying a sky projection?](#how-fast-is-copying-a-sky-projection)

## How fast is SkyCoord with two Python lists?

For 899,259 ZTF positions, `SkyCoord` took **32.28 s with Astropy**
and **487 ms with Rastropy**. The entire 2° search went from
**32.84 s to 1.06 s**. Both wrote the same 420,574 matches, byte for
byte, on the test machine.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development361/overview-mobile.svg">
  <img src="../benchmarks/development361/overview.svg" alt="Astropy vs. Rastropy on ZTF DR24. SkyCoord from lists 66.49×, full Parquet to FITS search 31.05× and a separate QTable from individual angles 49.34×.">
</picture>

```python
from astropy.coordinates import SkyCoord
import rastropy

original = SkyCoord(ra, dec, unit="deg", frame="icrs")
with rastropy.accelerate_angle_lists():
    accelerated = SkyCoord(ra, dec, unit="deg", frame="icrs")
```

Astropy normally converts each value to an angle. [Rust](../../rust/src/angle_lists.rs)
collects each list in one pass, then Astropy builds the frame. The search
includes that call. The last row measures a separate table construction.

**Already have arrays?** Keep them. With the same precision, stock
Astropy took **130 ms** for the entire search using NumPy arrays.

[Compare all three sizes](../benchmarks/development361/README.md) ·
[Check input limits](../coordinate-batches.md#lists-of-numbers-or-angles) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development361/compare.html)

## How much faster are Earth-fixed positions?

`EarthLocation.from_geodetic` converts longitude, latitude and height
to Cartesian coordinates. For **113 observatories**, Rastropy cut
the time for individual conversions from **17.74 ms to 2.27 ms**.
Reading the registry, assigning site names and writing ECSV took
**25.91 ms with Astropy and 10.36 ms with Rastropy**.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development363/overview-mobile.svg">
  <img src="../benchmarks/development363/overview.svg" alt="Astropy versus Rastropy. For 113 sites, individual conversions ran 7.81× as fast and JSON to ECSV ran 2.50× as fast. For 4,076,144 Fermi positions, one conversion ran 1.90× as fast and FITS to FITS ran 1.06× as fast.">
</picture>

With only the coordinate scope, **4,076,144 Fermi LAT positions** took 154 ms with
Astropy and 81 ms with Rastropy. The full FITS job took 1.429 s and
1.348 s respectively. The next comparison also speeds up FITS close.
All output files matched byte for byte.

```python
from astropy.coordinates import EarthLocation
import rastropy as rt

# Longitude and latitude in degrees, height in metres.
point = (-155.47, 19.82, 4139.0)
original = EarthLocation.from_geodetic(*point)
with rt.accelerate_geodetic():
    fast = EarthLocation.from_geodetic(*point)
assert original.value.tobytes() == fast.value.tobytes()
```

**If you only need positions**, try passing arrays first. For the
same 113 sites, one vector call in original Astropy took 178 µs,
versus 17.74 ms for 113 scalar calls. That **99.92×** gain comes
from batching. Rust brought the same vector call down to **23 µs**
(7.69×). A vector alone leaves out registry names and aliases.

[Compare five inputs](../benchmarks/development363/README.md) ·
[Original and accelerated scripts](../scripts.md#observatory-and-spacecraft-positions) ·
[Parity and limitations](../benchmarks/development363/PROOF.md) ·
[Download interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development363/compare.html)

### Which change speeds up the Fermi job?

With the same eight input files on one machine, the **full job ran
1.42× as fast**, saving 29.8% of the time. The largest gain came from
copying FITS columns when closing each file.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development364/overview-mobile.svg">
  <img src="../benchmarks/development364/overview.svg" alt="4,076,144 Fermi LAT rows. Original Astropy vs. Rastropy. HDUList.close 595 ms vs 279 ms, 2.13×. EarthLocation.from_geodetic 132 ms vs 90 ms, 1.46×. Full FITS job 1.217 s vs 0.864 s, 1.42×.">
</picture>

The first two rows measure one scope at a time. The last uses both.
At 17,061 rows the full job showed no clear gain. This follow-up timed
all settings together on a different machine from the earlier trial.

```python
from examples.fermi_earth import track
import rastropy as rt

# Same ordered spacecraft files and two fresh output paths
original = track(paths, "stock.fits")
with rt.accelerate_geodetic(), rt.accelerate_fits_close():
    fast = track(paths, "both.fits")
```

[Compare each scope at four sizes](../benchmarks/development364/README.md) ·
[When the copies run](../fits-columns.md#keeping-columns-after-a-fits-file-closes) ·
[Download interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development364/compare.html)

## How fast is moving Gaia positions to a new epoch?

For **6,306,468 stars**, Astropy's `SkyCoord.apply_space_motion` took
**6.00 s**, falling to **5.41 s** with Rastropy. Rust converts the
positions and rates. Astropy still handles time scales, propagation
through ERFA and the returned coordinates.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development365/overview-mobile.svg">
  <img src="../benchmarks/development365/overview.svg" alt="Astropy vs. Rastropy for 6,306,468 Gaia DR3 stars. FITS to FITS 6.803 s vs 6.092 s, 1.11×. Lightkurve correction 6.568 s vs 5.868 s, 1.12×. apply_space_motion 6.000 s vs 5.409 s, 1.11×. represent_as 1.876 s vs 0.526 s, 3.57×.">
</picture>

The **3.57×** speedup applies to the inner conversion only. Reading a
FITS catalog, applying Lightkurve's correction from J2016 to J2025 and
saving the positions took **6.80 s vs 6.09 s**. Every output file matched
byte for byte. These timings overlap.

```python
from astropy.time import Time
import rastropy as rt

# stars is an ICRS SkyCoord with proper motions and an observation epoch.
target = Time(2025.0, format="jyear", scale="tcb")
original = stars.apply_space_motion(new_obstime=target)
with rt.accelerate_space_motion():
    fast = stars.apply_space_motion(new_obstime=target)
```

[Compare four catalog sizes](../benchmarks/development365/README.md) ·
[Inputs and warning behavior](../coordinates.md#stellar-proper-motion) ·
[Download interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development365/compare.html)

## How fast is collecting positions with units?

**The full ZTF catalog ran 2.46× as fast.** Reading 899,259 positions,
building individual degree pairs, collecting them in radians and
transforming to Galactic coordinates took **4.987 s with Astropy**
and **2.026 s with Rastropy**. If you can keep the numeric columns
together, vectorized Astropy finished in **130 ms**.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development343/total-mobile.svg">
  <img src="../benchmarks/development343/total.svg" alt="Full ZTF catalog for 16,384, 131,072 and 899,259 positions. Rastropy ran 2.63×, 3.13× and 2.46× as fast as Astropy. Array skips creating individual objects.">
</picture>

**What changed?** Prior Rastropy accelerated the constructor. The new
scope also covers `list(degrees)`. Rust checks the current unit as each
position is requested. NumPy builds a view that shares the original
storage. On the full catalog this step alone ran **1.06×** as fast as
Astropy. The full job's **1.048×** gain over prior Rastropy fell below
the study's 1.05× threshold.

```python
from astropy import units as u
import rastropy

points = list(degrees)                  # Astropy, one Quantity per position
original = u.Quantity(points, unit=u.rad)
with rastropy.accelerate_quantities():
    points = list(degrees)              # Rastropy accelerates both calls
    result = u.Quantity(points, unit=u.rad)
```

<details>
<summary>Compare the time spent building the list</summary>

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development343/iteration-mobile.svg">
  <img src="../benchmarks/development343/iteration.svg" alt="Building the list of degree pairs ran 1.16×, 1.10× and 1.06× as fast as Astropy across the three catalog sizes.">
</picture>

</details>

[Compare iteration and the full job](../benchmarks/development343/README.md) ·
[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development343/compare.html) ·
[Check iterator behavior](../benchmarks/development343/PROOF.md)

### What if I already have a list?

The earlier [constructor study](../benchmarks/development342/README.md)
placed only the collection call inside the scope.
For 899,259 ZTF positions already stored as individual Quantities,
`u.Quantity(points, unit=u.rad)` took **3,020 ms with Astropy** and
**45.66 ms with Rastropy**. The paired speedup was **69.15×**
(95% interval 57.22–74.14×).

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development342/collect-mobile.svg">
  <img src="../benchmarks/development342/collect.svg" alt="Collecting 16,384, 131,072 and 899,259 paired ZTF positions. Rastropy ran 40.21×, 62.47× and 69.15× as fast as Astropy.">
</picture>

**Astropy** checks the list in Python before stacking. **Prior**
accelerates stacking. **Rastropy** now [checks and gathers the pairs in
Rust](../../rust/src/quantity.rs) in the same pass. Astropy still converts
degrees to radians.

```python
from astropy import units as u
import rastropy

original = u.Quantity(points, unit=u.rad)
with rastropy.accelerate_quantities():
    result = u.Quantity(points, unit=u.rad)
```

**Already have numeric columns?** Keep them together. The purple
**Array** measurement uses `degrees.to(u.rad)` on a single Quantity.
It took **0.660 ms** for the same conversion. Dots mark very short bars.

Reading the catalog, creating the individual objects, collecting them
and transforming to Galactic coordinates took **5.107 s with Astropy**
and **2.134 s with Rastropy**. The full job ran **2.37×** as fast.
The array path skipped the list and took **133.56 ms** in total.

[Compare all three catalog sizes](../benchmarks/development342/README.md#from-parquet-to-galactic-coordinates) ·
[Open the offline chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development342/compare.html) ·
[Try the example](../benchmarks/development342/README.md#reproduce) ·
[Check parity](../benchmarks/development342/PROOF.md)

## How fast is SkyCoord on text?

For 262,144 ZTF positions, `SkyCoord` took **17.245 s with Astropy**
and **0.162 s with Rastropy**. Rust parses the list of strings directly.
Astropy builds the coordinate object. The paired speedup was **106.93×**
with a 95% interval of 104.55–107.37×.

```python
from astropy.coordinates import SkyCoord
import rastropy

# One string per position, such as "13.98378400 -27.63908200".
original = SkyCoord(lines, unit="deg")
with rastropy.accelerate_angle_parsing():
    accelerated = SkyCoord(lines, unit="deg")
```

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development324/sky-positions-mobile.svg">
  <img src="../benchmarks/development324/sky-positions.svg" alt="SkyCoord with accelerate_angle_parsing ran 106.93× as fast as Astropy on 262,144 decimal ZTF positions. The whole file job ran 33.17× as fast. The Galactic latitude selection on 105,783 SDSS quasar names ran 100.32× as fast.">
</picture>

The ZTF file job includes reading text, transforming to Galactic coordinates
and writing results. It took **0.532 s** with Rastropy. If the file has
two numeric columns, NumPy and stock Astropy completed it in **0.402 s**.

The SDSS job starts with quasar names in memory. Both versions selected
the same 73,277 objects. Its interval of **98.66–101.17×** crosses 100×.
See [all three ZTF sizes, the SDSS code and faster format-specific readers](../benchmarks/development324/README.md).

## World coordinate systems

### How fast are sky axes and projected pixel sizes?

Extracting the sky axes of an HI4PI radio cube took **40.14 µs in
Astropy** and **18.61 µs with Rastropy**. Adding a pixel scale
calculation gave a combined speedup of **2.23×**. Planning a mosaic
of eight 2MASS images showed no clear gain.

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development360/overview-mobile.svg">
  <img src="../benchmarks/development360/overview.svg" alt="Astropy vs Rastropy. HI4PI sky axes 2.16×, axes plus pixel scales 2.23×, Herschel pixel area 1.99×, 2MASS mosaic planning 1.01× with no clear gain, BASS FITS job 8.552 s vs 6.388 s or 1.34×.">
</picture>

```python
from astropy.wcs import utils
import rastropy as rt

# w is the Astropy WCS of the cube.
original = utils.proj_plane_pixel_scales(w.celestial)
with rt.accelerate_wcs_axes():
    accelerated = utils.proj_plane_pixel_scales(w.celestial)
```

**Astropy** uses temporary axis names to track the selection. **Rastropy**
uses [Rust](../../rust/src/wcs_axes.rs) to restore the names and sizes and to
compute the scale of each axis. WCSLIB still selects the axes. These
calls use image headers and leave pixel intensities untouched.

The **BASS** job includes FITS input, selection, 132,312 detector models
and a byte-identical FITS export. If you only need sizes from normalized
linear matrices, [a NumPy rewrite](../benchmarks/development360/README.md#when-can-i-skip-the-wcs-loop)
was faster still at **312 ms**. It skips WCS construction and validation.

[Run the FITS example](../scripts.md#measuring-projected-pixel-sizes) ·
[All 15 timings](../benchmarks/development360/REPORT.md) ·
[Interactive charts](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development360/compare.html)

### How fast is copying a sky projection?

Each batch cycles through the sky projections of four H.E.S.S. observations.
For **16,384 copies**, Astropy took **1.800 s**, the earlier Rastropy
frame scope took **1.195 s** and the WCS scope took **0.887 s**.
The median paired speedup over Astropy was **2.11×** (95% interval 1.97–2.26×).

<picture>
  <source media="(max-width: 640px)" srcset="../benchmarks/development341/copies-mobile.svg">
  <img src="../benchmarks/development341/copies.svg" alt="Astropy, earlier frame copies and Rastropy WCS copies. 256 copies 2.04×, 2,048 copies 2.07×, 16,384 copies 2.11×.">
</picture>

**Astropy** builds a blank WCS and copies cached sky coordinates in
Python. **Prior** uses `accelerate_frame_copies()`. **Rastropy** uses
[Rust](../../rust/src/wcs_components.rs) to copy supported coordinate metadata
and lets Astropy copy the projection. A change to the copy’s reference
pixel leaves the original intact.

```python
import rastropy

original = w.deepcopy()
with rastropy.accelerate_wcs_copies():
    accelerated = w.deepcopy()
```

[Try the example](../scripts.md#copying-a-sky-projection) ·
[Switch baselines](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development341/compare.html) · [Review the copy checks](../benchmarks/development341/PROOF.md)
