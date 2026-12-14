# Spherical coordinates, rotations and longitude wrapping

Use `rastropy.accelerate_geometry()` around existing Astropy code or a
downstream client. This is an opt-in feature. Inside the scope, the public
classes remain Astropy's. Importing Rastropy alone does not change any of the six methods.

```python
import numpy as np
from astropy import units as u
from astropy.coordinates import Angle, CartesianRepresentation, SphericalRepresentation
import rastropy

x = np.linspace(-1.0, 1.0, 131072)
position = CartesianRepresentation(x * u.m, (1 - x) * u.m, (2 * x) * u.m)
matrix = np.array([[0., -1., 0.], [1., 0., 0.], [0., 0., 1.]])
longitude = Angle(x * 300, unit=u.deg)
expected = position.transform(matrix)
reference = SphericalRepresentation.from_cartesian(expected)
with rastropy.capture_dispatch() as calls, rastropy.accelerate_geometry():
    rotated = position.transform(matrix)
    spherical = SphericalRepresentation.from_cartesian(rotated)
    xyz = spherical.to_cartesian()
    wrapped = longitude.wrap_at(180 * u.deg)

assert rotated.xyz.value.tobytes() == expected.xyz.value.tobytes()
assert spherical.lon.value.tobytes() == reference.lon.value.tobytes()
assert xyz.x.unit == u.m
assert np.all((-180 <= wrapped.degree) & (wrapped.degree < 180))
print(calls)
```

The reference call above both supplies a comparison and allows Astropy to
register its lazy ERFA unit converter. First use can delegate. Omit the
comparison and tracing for normal use. `wrap_at` makes a copy by default.
Its `inplace=True` form mutates and returns `None`, as in
[Astropy](https://docs.astropy.org/en/stable/api/astropy.coordinates.Angle.html).

## When this helps

[SunPy's differential rotation example](https://docs.sunpy.org/en/stable/generated/gallery/differential_rotation/reprojected_map.html)
uses large coordinates indirectly through `Map.reproject_to`. A caller
can enter the scope outside SunPy's solar and spherical screen contexts.
The [full example study](benchmarks/development229/REPORT.md) contains a
local data replay including both plots. The
[measurements](benchmarks/development229/METRICS.md) separate the
complete example from timing a single operation in memory.

The accelerated paths require 4,096 through 67,108,864 aligned native float64 elements
in one dimension, little-endian storage, the pinned Astropy 7.2.4,
NumPy 2.5.5 and pyerfa 2.0.1.5, unchanged checked bindings and default
NumPy error settings. Use ordinary IEEE round-to-nearest arithmetic.
No hardware rounding mode check is made. Allocation and valid buffer
lifetimes are caller assumptions.

* **Spherical conversion.** Both
  [SphericalRepresentation](https://docs.astropy.org/en/stable/api/astropy.coordinates.SphericalRepresentation.html)
  and UnitSphericalRepresentation support `to_cartesian()` and
  `from_cartesian(cart)`. Use plain 1D longitude and latitude arrays in
  radians, degrees or arcseconds, with a matching Quantity or Distance
  radius for the full representation. The reverse accepts separate
  components or a packed C-contiguous N×3 array with `xyz_axis=-1`.
  No differentials or extra metadata. Triples must satisfy the rotation
  limits below. Scaled angles are bounded by 8 and 2 radians respectively.
  Mixed NaN encodings go to Astropy. In the [timings](benchmarks/development229/METRICS.md)
  the unit-sphere forward conversion was slower at 131,072 rows.
  Leave the scope off for that operation in isolation.
* **Rotation.** Use the exact
  [CartesianRepresentation](https://docs.astropy.org/en/stable/api/astropy.coordinates.CartesianRepresentation.html)
  with three plain Quantity or Distance components of equal shape and identical unit
  object, no differentials and a plain aligned 3×3 float64 or integer array. Integer matrix elements
  must have magnitude at most 2^53. Each
  component may have stride 8 or 24 bytes. A representation constructed
  from a single packed array that retains its own cached xyz storage
  delegates. Matrix entries must be finite. Absolute finite values up to
  2^400 are accepted. A triple may contain quiet NaNs of one bit pattern.
* **Wrapping.** The destination must be an exact Angle or Longitude with
  writable, contiguous storage. Supported units are degrees, radians and
  arcseconds. Use a scalar native float64 limit equivalent to 180° or 360°.
  The test uses the actual converted value. Let P be a full turn and
  L the limit minus P. For each finite element v, the rounded difference
  v − L must lie in [−P, 2P). Quiet NaNs are preserved. A full input
  scan precedes mutation. Small arrays, wider ranges, signaling NaNs,
  unsupported scalar limits and other cases use the original method.

## Scope and limits

The scope temporarily changes six class bindings in the process. The
owning main-thread context selects Rust. Other threads use Astropy.
Nested scopes restore the original methods on exit, including after
exceptions, unless another caller has replaced them. Saved bound methods
can bypass routing. Reflection and concurrent class modification are
outside the compatibility claim. To force the reference, use
`with rastropy.use_backend("astropy"):` or set
`RASTROPY_DISABLE_ACCELERATION=1`.

See the [parity and proof record](benchmarks/development229/PROOF.md)
for the exact comparisons, tested failures, floating-point assumptions
and remaining gaps.
