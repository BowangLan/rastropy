# Matching catalogs and searching by radius

## Nearest-neighbor matching

Use `query.match_to_catalog_sky(catalog)` on a Rastropy query or
`match_coordinates_sky(query, catalog)` on existing Astropy objects.
Both return Astropy's `CoordinateMatchResult`. Choose one interface for
repeated calls. By default the method uses `_kdtree_sky` and the function
uses `kdtree_sky`, so switching between them can build a second tree.

### First match on large catalogs

For existing Astropy code use `rastropy.accelerate_geometry()` around
the SkyCoord method. The Rastropy SkyCoord method and the local
`rastropy.coordinates.match_coordinates_sky` function also work directly.
The scope leaves the standalone Astropy function unchanged.

```python
import numpy as np
from astropy.coordinates import SkyCoord
import rastropy

ra = np.linspace(15.0, 16.0, 100_000)
dec = np.full_like(ra, 38.0)
red = SkyCoord(ra, dec, unit="deg")
green = SkyCoord(ra, dec + 0.0001, unit="deg")
with rastropy.accelerate_geometry(workers=2):
    indices, separations, chords = green.match_to_catalog_sky(red)
assert np.array_equal(indices, np.arange(len(red)))
```

For rank one, use direction-only ICRS or Galactic catalogs in the
same frame. Both lengths must be 8,192 to 5,000,000 inclusive, with
at most four times as many reference rows as queries. The inputs are
ordinary 1D float32 or float64 angles. See the
[complete conditions](benchmarks/development308/PROOF.md).

Astropy builds and installs its usual SciPy KDTree. Rust uses the
catalog positions and row order to construct temporary bounding boxes
for the first query. The extra index costs memory and ends with the
call. Close ties go back to SciPy using that same tree. Repeated
queries with a cached tree skip the new index. The [ZTF measurements](benchmarks/development308/README.md)
separate these cases and report peak memory.

### Repeated matches

```python
import numpy as np
import astropy.units as u
import rastropy
from rastropy.coordinates import SkyCoord

catalog = SkyCoord(np.arange(4096) / 100, np.zeros(4096), unit="deg")
first = SkyCoord([1.01], [0.0], unit="deg")
second = SkyCoord([2.02, 3.03], [0.0, 0.0], unit="deg")
first.match_to_catalog_sky(catalog)
with rastropy.capture_dispatch() as routes:
    row, angle, chord = second.match_to_catalog_sky(catalog)
assert row.tolist() == [202, 303] and (angle < 1 * u.arcsec).all()
print(routes)
```

In this small example Astropy handles the initial lookup and builds SciPy's KDTree.
Repeated calls on eligible direction data skip conversion of the entire
catalog to obtain its Cartesian unit. SciPy still selects each neighbor.
Rust scans ordinary mutable angle columns for nonfinite values before
the shortcut. A cache hit does **not** make catalog mutations safe.
If positions change, construct a new catalog or clear the old tree just
as with Astropy. Otherwise even the reference can return a stale index.

The shortcut targets unchanged, one-dimensional ICRS or Galactic
catalogs of at least 2,048 rows. The query can be scalar or one-dimensional
and must share the frame. It requires plain unit-sphere coordinates with
contiguous native float64 angles, no motion, and a genuine cached SciPy
tree under a nonempty string key. Built-in integer ranks 1 through 8
are supported. For a catalog matched against itself, rank 2 requests
the second nearest point. Duplicate positions can tie. Astropy handles
other ranks and shapes, distances, frame conversions, and uncached calls.

For long-lived, unchanging data, both packages accept ICRS coordinates
backed by immutable bytes. The copies in this example cost time and
memory. Use them only when repeated calls justify the cost.

```python
from astropy.coordinates import ICRS, Latitude, Longitude

def frozen_icrs(ra_deg, dec_deg):
    def snapshot(values):
        return np.frombuffer(np.asarray(values, dtype=np.float64).tobytes(), dtype=float)

    lon = Longitude(snapshot(ra_deg), unit=u.deg, copy=False)
    lat = Latitude(snapshot(dec_deg), unit=u.deg, copy=False)
    return SkyCoord(ICRS(lon, lat, copy=False), copy=False)

frozen = frozen_icrs(np.arange(4096) / 100, np.zeros(4096))
with rastropy.capture_dispatch() as routes:
    for query in (first, second, first):
        query.match_to_catalog_sky(frozen)
print(routes)
```

On the pinned build these three calls select `astropy`, `rust`, then
`cache` for the matching operation. A weak key associates the tree with
the two verified bytes objects for as long as that tree lives. Marking
an array read-only alone does not prove that no writable alias exists.
The [domain and parity report](benchmarks/development221/PROOF.md)
lists additional guards and limitations. The
[measurements](benchmarks/development221/REPORT.md) include a single
vectorized Astropy call for workloads where all positions arrive together.

## Radius searches in sky and physical coordinates

Use the public function on existing Astropy objects, or the method on a
Rastropy catalog. Both return Astropy's `CoordinateSearchResult`. Each row
describes **one pair** within the limit. A query may match zero, one or many
catalog entries, including itself.

```python
import numpy as np
from astropy import units as u
from rastropy.coordinates import SkyCoord, search_around_sky

ra = np.arange(64) * u.deg
dec = np.zeros(64) * u.deg
catalog = SkyCoord(ra, dec, distance=np.full(64, 1.0) * u.kpc)
targets = SkyCoord(ra + 0.25 * u.arcsec, dec, distance=np.full(64, 1.0) * u.kpc)
radius = np.linspace(0.5, 1.5, 64) * u.arcsec
i, j, angle, distance = search_around_sky(targets, catalog, radius)
close = catalog.search_around_3d(targets, 0.1 * u.pc)
assert len(i) == len(close[0]) == 64
```

The first index selects targets and the second selects catalog rows.
The angular result is an Angle. The last output is physical distance when
both inputs provide distance. Otherwise the angular search returns the
dimensionless chord length, `2 sin(angle / 2)`. Use `search_around_3d` with
distances on both inputs. A scalar limit and an array of identical limits
can produce **different orders within each target**. Code comparing results
as sets alone can miss this observable difference.

The functions are also available in `rastropy.coordinates.matching`.
A plain `astropy.coordinates.SkyCoord` retains its own original methods.
Rastropy's SkyCoord is a subclass with different type and pickle identity.
Nothing here patches Astropy, SciPy or existing method bindings.

## Fast domain and state

The dispatch guard in [matching.py](../src/rastropy/coordinates/matching.py)
requires Astropy 7.2.4, NumPy 2.5.5, SciPy 1.18.1, 64-bit NumPy integers
and default NumPy floating-point error settings. The published tests ran on
CPython 3.12, Linux x86-64.

* Pass two ordinary one-dimensional SkyCoord arrays in the same frame,
  either ICRS or Galactic. Query length is 32 through 5,000,000. Catalog
  length is 1 through 5,000,000. Use finite float64 spherical data, with
  no attached velocities, extra frame attributes or custom transforms.
  Absolute distance values must be at most 10⁶⁰ in the input unit.
* Use a finite, nonnegative float64 Quantity, Angle or Distance, either a
  scalar or exactly one limit per target. The supported standard units are
  rad, deg, arcmin, arcsec and mas for sky angles, and m, km, au, pc, kpc,
  Mpc and Gpc for lengths. The numerical input limit is 10⁹⁰. Angular
  apertures must be at most 0.01 rad. For 3D, the largest absolute Cartesian
  component across both sets in the catalog unit must be in [10⁻⁹⁰, 10⁹⁰].
  The maximum radius must be at most one percent of that component.
* Use an unmodified cache and an ordinary nonempty string or boolean for
  `storekdtree`. Astropy builds or reuses a real SciPy KDTree. The function
  defaults use `kdtree_sky` and `kdtree_3d`, while methods use
  `_kdtree_sky` and `_kdtree_3d`. An angular search with `True` follows the
  reference's unusual behavior of looking up the boolean key and writing
  `"kdtree"`. False disables persistent tree storage for this operation.
  Use different keys for the two metrics. Rebuild coordinates after changing
  values. Stale or tampered caches and concurrent mutation are outside the
  supported equivalence claim.

The [Rust code](../rust/src/sky_search.rs) builds a temporary grid per call
from the tree's coordinates. It copies native inputs before releasing the
GIL. A row whose distance may lie on the edge goes to SciPy for the complete
row when radii vary. For a scalar edge, all ambiguous vector rows, or a
declined grid, the original search runs. So do unsupported calls, including
scalar coordinates and shape errors. The grid gives up after 8 million
accepted pairs or 128 times the sum of the input lengths in hash-chain visits.
These limits bound the native search work and stored native pairs. They do
not cap the size of the subsequent reference result or repaired rows.

Astropy performs the final separation calculations. To force the reference
route use `with rastropy.use_backend("astropy"):` around the call. To check the
route use `with rastropy.capture_dispatch() as log:` and inspect the search
operation separately from any frame transform.

## Evidence

See the [differential tests](../tests/test_sky_search.py),
[proof obligations](benchmarks/development216/PROOF.md) and
[measurements](benchmarks/development216/REPORT.md). Exact array comparisons
cover the tested calls. No uniform floating-point or arbitrary-cache
equivalence proof is claimed. Runtime and memory depend on radius, density,
number of matches and cache state. A prepared search excludes input parsing
and radius calculation.

Reference behavior follows the [Astropy catalog guide](https://docs.astropy.org/en/stable/coordinates/matchsep.html)
and the [pinned matching implementation](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/matching.py).
