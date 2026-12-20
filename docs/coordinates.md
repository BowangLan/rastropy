# Coordinate compatibility and numerical obligations

For existing Astropy and SunPy programs, the optional
[geometry scope](solar-geometry.md) handles spherical conversions, large Cartesian transforms
and angle wrapping. Its [parity record](benchmarks/development229/PROOF.md)
covers array bytes, mutations, warning order and scoped method restoration.

For observatories and orbit tracks use [Earth-fixed positions](#earth-fixed-positions).

The coordinate namespace shares Astropy objects and provides a local
`SkyCoord`, the spherical pair functions and the [radius searches](sky-search.md).
The canonical `rastropy.coordinates.sky_coordinate` module exposes the
same local SkyCoord class. As a subclass, it has different class identity
and pickle bytes. The local constructor can batch [combined ICRS
strings](angle-parsing.md#combined-sky-positions) without changing
Astropy. The optional [coordinate scope](coordinate-batches.md) wraps construction,
NumPy assembly and the frame separation helper. Neither route replaces the frame graph or
representation registries.

## Angular offsets

For a field center or a pair of matched catalogs, keep Astropy's
`SkyCoord` and use the geometry scope. A cold call lets Astropy register
its frame and unit converters. The next eligible call uses Rust.

```python
from astropy.coordinates import SkyCoord
import astropy.units as u
import rastropy

center = SkyCoord(359.99, 15.0, unit="deg")
stars = SkyCoord([0.01, 359.98], [15.02, 14.90], unit="deg")
with rastropy.accelerate_geometry():
    center.spherical_offsets_to(stars[:1])
    east, north = center.spherical_offsets_to(stars)
print(east.to(u.arcsec), north.to(u.arcsec))
```

For catalog residuals, call `first.spherical_offsets_to(second)` with
matching shapes. Positive components point toward increasing longitude
and latitude in the local frame. Both results are writable Astropy
`Angle` objects in degrees. The local `rastropy.coordinates.SkyCoord`
also selects this path directly. The first call can cost more than a
subsequent call, so the extra small warmup above is optional.
Standard coordinate metadata survives copies made with `SkyCoord(existing)`
and stays untouched during the offset calculation.

Use direction-only ICRS or Galactic data in the same frame. Supported
inputs have ordinary contiguous float32 or float64 angles in degrees
or radians. Distances, motion, other frames, general broadcasting and
modified transformation paths retain reference handling. See the
[full contract](benchmarks/development307/PROOF.md) and the
[ZTF catalog study](benchmarks/development307/README.md).

## Repeated observation times

Use `rastropy.coordinates.get_sun(times)` directly, or keep existing Astropy
and Astroplan imports and wrap a synchronous block on the main thread.

```python
import numpy as np
import rastropy
from astropy.coordinates import get_sun
from astropy.time import Time

times = Time(np.repeat([57400.25, 57401.125], 128), format="mjd", scale="utc")
with rastropy.accelerate_observing():
    first = get_sun(times)
    second = get_sun(times[::-1].copy())
assert np.array_equal(first.cartesian.xyz, second.cartesian.xyz[:, ::-1])
```

The scope temporarily wraps four top-level PyERFA functions, Astropy's
apparent body position helper and the function on Astropy's standard
ICRS to GCRS transform. It uses
Rust to find identical two-part dates, computes new rows with ERFA, and
returns independent arrays in input order. Each function keeps at most
65,536 dates until exit. Short requests no longer displace a larger grid
just because of its size. Date grids with little repetition may cost more.
Bindings are visible to other callers. Keep this scope separate from the
older `reuse_ephemerides` and `reuse_precession_nutation` scopes.
See the [input limits, ownership assumptions and parity evidence](benchmarks/development262/PROOF.md).

### Interleaved observing grids

Keep one scope around a series of observations. This lets a scheduler
alternate a night of samples with the start, midpoint and end of an
individual exposure. The [Rust index](../rust/src/epoch_rows.rs) now
persists for each of `epv00`, `pnm06a`, `c2i06a` and `moon98`. This
supersedes the older small-request eviction policy in the linked study.
There is no interpolation. A completely warm request still evaluates one
row with the original ERFA function.

The invariant at a call boundary is a one-to-one mapping between the
retained pairs of binary64 words and the filled prefix of each private
answer array. Each hit reuses the exact label. Each miss appends one
label and records the first input row for that pair. A late invalid
word or excess miss removes exactly the keys added by this request.
The original ERFA function handles the rejected request in full.

On success the [scope](../src/rastropy/_observing.py) stores one answer
per new key, in first-occurrence order. Storage grows to a power of two
between 16 and 65,536 entries. Only the initialized prefix can be read.
If the union exceeds 65,536 entries, current labels still address the
temporary union. For the next request the new keys alone are numbered
from zero and the stored answers follow the same order. A complete
cold result goes directly to the caller after a private copy. An expanded
result is a fresh gather. A failed calculation discards the detached
entry, so the next request cannot read a partially filled table.

This proves label alignment by induction given ordinary library bindings,
unchanged inputs during calls and deterministic per-row ERFA behavior.
The latter remains an assumption across builds. [Finite-history tests](../tests/test_epoch_index.py)
and Rust unit tests cover invalid suffixes, signed zero, turnover,
storage edits and failures. They cannot prove all floating-point
side effects, resource errors or behavior with arbitrary callbacks.
The [Astroplan and SDSS benchmark](benchmarks/development271/README.md)
measures both the number of rows evaluated and the wall time of
complete applications.

### The Moon and Sun

Use the [repeated-date body calculation](bodies.md) for the built-in
lunar or solar ephemeris. The scope also accelerates earlier imports of
Astropy's `get_body`. The local `rastropy.coordinates.get_body` can
return a geocentric GCRS coordinate without changing global bindings.

### Apparent catalog directions

For many sources per exposure you can use the local class directly.
The following calculation leaves the Astropy frame graph untouched.

```python
import numpy as np
from astropy.coordinates import GCRS
from rastropy.coordinates import SkyCoord
from rastropy.time import Time

t = Time(np.repeat([57400.25, 57401.125], 128), format="mjd", scale="utc")
catalog = SkyCoord(np.linspace(0., 12., t.size), np.zeros(t.size), unit="deg")
directions = catalog.transform_to(GCRS(obstime=t))
```

With existing Astropy imports, use `accelerate_observing()` around the
transformation. Both paths evaluate the Earth and observer once per
distinct exposure and correct each individual direction. They require
at least 256 unmasked directions without distances and identical
grouping by both TT and TDB date pairs. The observer can be fixed or
have a different position and velocity at each exposure. Every component
must match exactly within an exposure. General frame
transforms continue through Astropy. See the
[numerical argument and limits](benchmarks/development263/PROOF.md).

## Degree separations

Use the original class in an opt-in scope when the surrounding code needs
the exact Astropy type. The scope accepts objects constructed before entry.

```python
import numpy as np
import rastropy
from astropy import units as u
from astropy.coordinates import SkyCoord

catalog = SkyCoord(np.array([359.99, 0.01, 180.]), np.zeros(3), unit="deg")
center = SkyCoord(0., 0., unit="deg")
with rastropy.capture_dispatch() as calls, rastropy.accelerate_coordinates():
    separation = catalog.separation(center)
assert (separation < 0.02 * u.deg).tolist() == [True, True, False]
print(calls)
```

The scope wraps the numerical helper that Astropy's frame method calls
after its origin checks and frame conversion. A prepared pair can qualify
even if the original frames differ. The local subclass also handles
same-frame, direction-only ICRS or Galactic pairs without a scope when
the self-transform is unchanged. A Rust dispatch for the new path is
recorded as `("coordinates.SkyCoord.separation", "rust", "degree Vincenty")`.

The prepared inputs must be ordinary Longitude and Latitude objects in
degrees. Each direction has aligned, C-contiguous components with matching
shape and dtype, from 1 to 16,000,000 values and rank at most two. Float32
and float64 in either byte order are supported. The directions can have
different precision. Use equal shapes or one scalar. Longitude must be
finite in [0, 360) and latitude finite in [−90, 90]. Masks, incompatible
shapes, custom metadata, nondefault NumPy error settings and unsupported
equivalencies return to Astropy. The arithmetic path requires Astropy
7.2.4 and NumPy 2.5.5. The original unit registry and Astropy's standard
cosmology redshift equivalency were tested.

Longitudes are subtracted in degrees before conversion. Each latitude
retains its own precision for sine and cosine. Rust computes products and
sums in tiles of at most 65,536 positions. NumPy evaluates the transcendental
functions and Astropy supplies the final degree Angle. These boundaries
matter for strict angular cuts. See the [parity argument](benchmarks/development226/PROOF.md)
and [measurements](benchmarks/development226/REPORT.md) for the precise
scope of the evidence and remaining limitations.

## Other native domains

Spherical pair functions accept float64 arrays and builtin float/NumPy float64
scalars, either all unitless radians or all ordinary angular Quantities/Angles.
They broadcast, accept readonly/strided/unaligned inputs, and normalize owned
native arguments to aligned storage. All values must be finite; longitudes are
bounded by four pi in absolute value and latitudes by pi/2. Scalar/small calls
and unsupported classes/dtypes/units use Astropy, preserving its specified
failures and warnings. Dispatch probes suppress their own conversion warnings;
reference execution emits the canonical warnings if fallback is selected.

Calibration on the current host showed fused pair operations benefit bounded
catalog sizes, while NumPy's existing implementation can be faster for very
large arrays. The global separation function therefore accepts 256 through 131,072 broadcast
points and native position angle 256 through 32,768 points. These are performance
gates, not astronomical restrictions: other sizes still work via Astropy.
Position angles within a numerator norm of 1e-12 of coincidence/antipodes use
the reference because orientation becomes ill-conditioned.

SkyCoord transforms accelerate ICRS/Galactic **direction-only** catalogs with at
least 8,192 points. Source data must be an ordinary UnitSphericalRepresentation
with no mask, distance, differential, auxiliary frame attributes or custom class.
Other transformations retain Astropy. Target frame representation and merge
controls are checked. Other local SkyCoord separations and position angles use the pair domain only
for matching ordinary direction frames with an empty self-transform graph.

Only unchanged, ordinary built-in matrix transformation chains are trusted.
Graph alterations, nonlinear/custom transforms and mutated matrix functions
select Astropy. The small reference-derived basis matrix is recalculated for
accepted transformations rather than assuming cached frame bias constants never
change. Native evaluation fuses spherical conversion, rotation and inverse
conversion. Points with cylindrical norm below 1e-3, or longitude atan2 within
1e-9 radians of the 0/360-degree cut, use a reference subset calculation.
If all points are sensitive the entire call uses Astropy. Mixed calls audit both
routes; pointwise matrix rotations permit subset evaluation without altering
other elements. This avoids amplifying tiny vector errors into pole-longitude
errors or a full-turn observable representation jump.

## Output and state

Separation returns Astropy's Quantity for the global function with angular units,
or ndarray for unitless inputs. Position angle returns an Astropy Angle. SkyCoord
separation retains the reference's degree output unit; position angle uses
radians. Rotated coordinates retain the reference's unit-spherical data type,
shape, frame and angle presentation. They allocate new data and do not mutate
the source. Unsupported frame attributes, proper motions, distances, masked
coordinates and custom subclasses retain the reference implementation.

Pickle preserves the accelerated class. Table mixin serialization deliberately
writes the canonical **Astropy SkyCoord** class tag through a local Info class.
Files can be read by unmodified Astropy without extending its secure constructor
allowlist. Reading them restores a reference SkyCoord; wrap it in Rastropy
SkyCoord to re-enable acceleration. ECSV tests check Table/QTable values,
metadata, masks, observation times and proper motions. This is value/state
interoperability, not serialization-byte or exact restored-class identity.

## Empirical evidence versus proof

The Vincenty formula and Cartesian rotation identities describe the same
exact-arithmetic operations as Astropy. That reasoning is not a machine-checked
proof of the Rust implementation. Randomized tests check global angles within
5e-13 radians and SkyCoord separations within 2e-12 degrees. Frame tests compare
longitudes within 1e-10 degrees and latitudes within 1e-11 degrees, including
near-pole fallback and exact wrap-boundary regressions. These are empirical
numerical targets, not global worst-case error guarantees on every CPU/NumPy
build. Different libm/vectorized trigonometric rounding remains an obligation;
frame graph internals also require revalidation across Astropy releases.

Fresh-process tests cover pre-import graph customization; additional cases cover
in-place matrix mutation, self-frame transforms, invalid destinations, warning
counts, subclass guards, disabled backend, readonly/unaligned data, NaN/Inf and
serialization state. Concurrent mutation of input buffers or arbitrary monkey-
patching of Astropy internals while executing a call is outside the domain.

Global unit equivalencies do not expand the native physical-angle domain.
Custom nonlinear conversions (for example length-to-angle) retain Astropy's
operation order; converting each operand before subtraction could otherwise
change the result. Regression tests exercise that state explicitly.

Assignment accepts the exact reference SkyCoord counterpart by normalizing it
to the local class before invoking Astropy's own frame/representation checks.
This allows reference-tagged table data to be assigned to accelerated catalogs.
Custom subclasses retain reference restrictions. Astropy's reverse-direction
strict class checks are not monkeypatched. Tests cover public assignment,
existing caches, representation-view changes followed by cache clearing, and
subsequent transformations.

## Earth-fixed positions

For an observatory, pass longitude, **geodetic** latitude and height above
the reference ellipsoid. Positive longitude points east. The result is an
ordinary Astropy `EarthLocation`. Its Cartesian coordinates rotate with
the Earth. They are different from inertial positions such as ICRS.

```python
import astropy.units as u
from astropy.coordinates import EarthLocation
import rastropy

# All arguments here are plain numbers in degrees and metres.
position = (-155.47, 19.82, 4139.0)
original = EarthLocation.from_geodetic(*position)
with rastropy.accelerate_geodetic():
    fast = EarthLocation.from_geodetic(*position)
assert original.value.tobytes() == fast.value.tobytes()
print(fast.x.to(u.km), fast.y.to(u.km), fast.z.to(u.km))
```

Use the same call for a whole track by passing three one-dimensional
float64 arrays. A scalar or a singleton can broadcast against the others.
Degree and radian quantities are accepted for the angles. A height in
kilometres preserves kilometres in the result. The default model is
normally WGS84. GRS80 and WGS72 are also supported.

The scope intercepts lookup on the shared class. Call the method
**inside** the block. A bound method saved earlier still runs Astropy.
The native path is enabled on the [qualified runtime and
inputs](benchmarks/development363/PROOF.md) only. Astropy handles
strings, named sites, units outside the supported set and invalid latitude.
A site registry can still use the accelerated conversions while it loads.
For a complete example, [run either script with and without the
scope](scripts.md#observatory-and-spacecraft-positions).

## Stellar proper motion

How far does a star move between two observations? Start with an ICRS
catalog at its stated reference epoch. In Gaia DR3, `pmra` already
includes cos(dec). Pass it as `pm_ra_cosdec` without scaling it again.
See the [Gaia column definitions](https://gea.esac.esa.int/archive/documentation/GDR3/Gaia_archive/chap_datamodel/sec_dm_main_source_catalogue/ssec_dm_gaia_source.html)
and [Astropy's propagation guide](https://docs.astropy.org/en/stable/coordinates/apply_space_motion.html).

```python
import numpy as np
import astropy.units as u
from astropy.coordinates import SkyCoord
from astropy.time import Time
import rastropy as rt

# Example arrays in degrees and milliarcseconds per year.
ra = np.linspace(10.0, 11.0, 8192)
dec = np.linspace(-32.0, -31.0, 8192)
pmra, pmdec = np.full(8192, -8.5), np.full(8192, 3.0)
start = Time(2016.0, format="jyear", scale="tcb")
end = Time(2025.0, format="jyear", scale="tcb")

def catalog():
    return SkyCoord(ra * u.deg, dec * u.deg, frame="icrs", obstime=start,
                    pm_ra_cosdec=pmra * u.mas / u.yr, pm_dec=pmdec * u.mas / u.yr)

original = catalog().apply_space_motion(new_obstime=end)
stars = catalog()  # A fresh frame avoids reusing the first conversion.
with rt.capture_dispatch() as calls, rt.accelerate_space_motion():
    advanced = stars.apply_space_motion(new_obstime=end)
print(calls)
for a, b in [(original.ra, advanced.ra), (original.dec, advanced.dec)]:
    assert a.unit == b.unit and a.value.tobytes() == b.value.tobytes()
```

Astropy can report an ERFA distance override when no distance was
provided. The scope keeps that warning. Use measured distances and
radial velocities when your science requires them. Keep the same calls
in an existing script with `python -m rastropy --scope space-motion --audit script.py`.

The [Rust code](../rust/src/space_motion.rs) computes positions and
the tangent components used by `SkyCoord.apply_space_motion`. Astropy
keeps the frame cache, time scales and propagation through ERFA. A hit
appears as `coordinates.UnitSphericalRepresentation.represent_as`.
A second call on the same object can reuse Astropy's cached conversion.

Use this scope for synchronous work on the main thread. It temporarily
changes a class method. The [supported domain and tests](benchmarks/development365/PROOF.md)
cover ordinary one-dimensional arrays of 1,024 to 16,777,216 directions,
with proper motions in mas/yr for the rate conversion. The qualified
build uses CPython 3.12 on Linux x86-64. Smaller arrays, full
distance-bearing representations and other cases can stay in Astropy.

[Compare Gaia DR3 calls and file times](benchmarks/development365/README.md)
for 16,384 to 6,306,468 stars. The fastest conversion ran 4.04× as
fast as Astropy. Full jobs ranged from 1.11× to 1.14×.
