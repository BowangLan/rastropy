# From longitude and latitude to x, y, z

[Open the offline chart](compare.html) ·
[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development363/compare.html) ·
[All timings](REPORT.md) · [How to reproduce](METHOD.md) · [Where it applies](PROOF.md)

Both programs call Astropy's `EarthLocation.from_geodetic`.
In the Rastropy scope, [Rust](../../../rust/src/geodetic.rs) wraps
longitudes, broadcasts inputs and computes Earth-fixed Cartesian
positions. Astropy still supplies the class, the registry, file
handling and conversions back to geographic coordinates.

<picture>
  <source media="(max-width: 640px)" srcset="overview-mobile.svg">
  <img src="overview.svg" alt="113 sites. Scalar calls 7.81×, complete ECSV export 2.50×. Fermi LAT with 4,076,144 records. One call 1.90×, complete FITS job 1.06×.">
</picture>

Compare the two bars within each row. **Shorter is faster**. Elapsed
times are medians. Speedups use the paired ratios and can differ
slightly from the ratio of the printed times. The measurements
exclude startup and downloads. The same files are warm in each case.

## A registry of 113 observatories

The [Astropy registry](https://github.com/astropy/astropy-data/blob/268364ef8954367a4d3defadd6bf5fc8b1445542/coordinates/sites.json)
has 113 records, 324 lowercase lookup keys and 407 names including
aliases. The [export script](../../../examples/observatory_sites.py)
builds the original registry and writes an ECSV table in input order.
The individual calls take **17.74 ms with Astropy and 2.27 ms with
Rastropy**. The full export takes **25.91 ms and 10.36 ms**.

<picture>
  <source media="(max-width: 640px)" srcset="sites-mobile.svg">
  <img src="sites.svg" alt="113 observatories. Individual conversions 7.81×, registry construction 3.83×, JSON through ECSV 2.50× and one vector conversion 7.69×.">
</picture>

**Just need the positions?** Pass all the coordinates at once. On the
same prepared quantities, original Astropy took **178 µs** to convert
all 113 in one call (99.92× relative to its own scalar loop). That gain
comes from changing the Python code. With both programs using one call,
Rastropy took **23 µs**. The vector lacks the individual name, alias
and metadata state of the registry.

```python
import numpy as np
import astropy.units as u
from astropy.coordinates import EarthLocation
import rastropy as rt

# Two sample points. The measurements use all 113 sites.
lon = np.array([-155.47, -0.001475]) * u.deg
lat = np.array([19.82, 51.477811]) * u.deg
height = np.array([4139.0, 46.0]) * u.m
original = EarthLocation.from_geodetic(lon, lat, height)
with rt.accelerate_geodetic():
    fast = EarthLocation.from_geodetic(lon, lat, height)
assert original.value.tobytes() == fast.value.tobytes()
```

## Fermi LAT spacecraft

The [FT2 example](../../../examples/fermi_earth.py) takes each recorded
interval, its starting geographic position and its altitude. It uses one
batch call for every track, treating the values as geodetic coordinates
on WGS84. From 17,061 to 4,076,144 positions, both paths matched the
[independent binary record checks](reference.py) and wrote identical files.

<picture>
  <source media="(max-width: 640px)" srcset="call-mobile.svg">
  <img src="call.svg" alt="Fermi LAT coordinate conversion for 17,061 through 4,076,144 positions. The largest call took 154 ms with Astropy and 81 ms with Rastropy.">
</picture>

In the eight-week job, conversion accounts for about **11%** of
the original runtime. Most of the work remains in reading, checking,
copying and writing the FITS data. The 17,061-row file job missed
the predeclared threshold for a meaningful speedup.

<picture>
  <source media="(max-width: 640px)" srcset="job-mobile.svg">
  <img src="job.svg" alt="End-to-end Fermi LAT jobs. At 4,076,144 positions, Astropy took 1.429 s and Rastropy took 1.348 s, a 1.06× speedup.">
</picture>

[Run either example](../../scripts.md#observatory-and-spacecraft-positions)
with and without the launcher. Each scoped job includes setup and teardown
of `accelerate_geodetic()`. When preparing the data yourself, check the
[assumptions on units and frames](METHOD.md#fermi-lat). Individual map
axes in an inertial frame differ from Earth-fixed axes.
