# Solar coordinates, rotations and translations

Use `rastropy.accelerate_geometry()` around existing Astropy code or a
downstream client. This is an opt-in feature. Inside the scope, the public
classes remain Astropy's. Importing Rastropy alone leaves the methods
unchanged. To run an existing script, use
`uv run python -m rastropy --scope geometry --audit script.py`.

```python
import numpy as np
from astropy import units as u
from astropy.coordinates import Angle, CartesianRepresentation, SphericalRepresentation
import rastropy

x = np.linspace(-1.0, 1.0, 131072)
position = CartesianRepresentation(x * u.m, (1 - x) * u.m, (2 * x) * u.m)
matrix = np.array([[0., -1., 0.], [1., 0., 0.], [0., 0., 1.]])
longitude = Angle(x * 300, unit=u.deg)
observer = CartesianRepresentation(0 * u.m, 0 * u.m, 1 * u.au)
offset = position - observer
expected = position.transform(matrix)
reference = SphericalRepresentation.from_cartesian(expected)
with rastropy.capture_dispatch() as calls, rastropy.accelerate_geometry(workers=4):
    shifted = position - observer
    lengths = position.norm()
    squared = position.dot(position)
    normal = position.cross(position)
    rotated = position.transform(matrix)
    spherical = SphericalRepresentation.from_cartesian(rotated)
    xyz = spherical.to_cartesian()
    wrapped = longitude.wrap_at(180 * u.deg)

assert shifted.xyz.unit is offset.xyz.unit
assert shifted.xyz.value.tobytes() == offset.xyz.value.tobytes()
assert not np.shares_memory(shifted.x, position.x)
assert rotated.xyz.value.tobytes() == expected.xyz.value.tobytes()
assert spherical.lon.value.tobytes() == reference.lon.value.tobytes()
assert xyz.x.unit == u.m
assert lengths.unit == u.m and squared.unit == u.m**2
assert not normal.xyz.value.any()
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
The [SunPy study](benchmarks/development279/METHOD.md) uses the original
example and both plots. It also calculates viewing angles at up to
16,777,216 positions on the solar disk and surrounding sky.
The [one-CPU measurements](benchmarks/development310/README.md) compare
the complete example with the cost of adding the observer position to
three grids sampled from the same image.

Use `workers=1` for serial execution. The argument accepts plain Python
integers from 1 to 8 or `None`. By default the cap is eight, reduced by
positive limits in `OMP_NUM_THREADS` and `RAYON_NUM_THREADS` (first
comma-separated value, at most nine decimal digits). An explicit value
overrides those environment hints. Linux x86-64 further limits the
worker count by available parallelism and one worker per 65,536 rows,
including the caller. Other platforms and short inputs run serially.
Wrapping always runs serially. An inner scope inherits the outer limit.

The accelerated paths require 4,096 through 67,108,864 aligned native float64 elements
per component in one to three dimensions, little-endian storage, the pinned Astropy 7.2.4,
NumPy 2.5.5 and pyerfa 2.0.1.5, unchanged checked bindings and default
NumPy error settings. Use ordinary IEEE round-to-nearest arithmetic.
Components must have row-major steps, either contiguous or interleaved
with a last stride of 24 bytes, with no singleton dimensions. The
conversion, rotation and product kernels check floating-point controls
on Linux x86-64. Other platforms and wrapping rely on the caller for
these settings, as well as valid storage and buffer lifetimes.

* **Spherical conversion.** Both
  [SphericalRepresentation](https://docs.astropy.org/en/stable/api/astropy.coordinates.SphericalRepresentation.html)
  and UnitSphericalRepresentation support `to_cartesian()` and
  `from_cartesian(cart)`. Use plain longitude and latitude arrays in
  radians, degrees or arcseconds, with a matching Quantity or Distance
  radius for the full representation. The reverse accepts separate
  components or a packed C-contiguous array with final axis of length
  three and `xyz_axis=-1`.
  No differentials or extra metadata. Triples must satisfy the rotation
  limits below. Scaled angles are bounded by 8 and 2 radians respectively.
  Mixed NaN encodings go to Astropy. In the [timings](benchmarks/development229/METRICS.md)
  the unit-sphere forward conversion was slower at 131,072 rows.
  Leave the scope off for that operation in isolation.
* **Translations.** Add or subtract two Cartesian representations of
  equal shape, or shift a grid by a single position. Each axis keeps the
  left unit. For example, `grid - observer` can combine a meter grid and
  an observer in astronomical units. Rust writes directly to three
  independent output arrays. These support later in-place edits.
  Exact Quantity components with identical units and ordinary length
  conversions are eligible. A Distance on either side yields a Distance
  on that axis. The [solar benchmark](benchmarks/development310/METHOD.md)
  and [parity limits](benchmarks/development310/PROOF.md) describe how
  this works for a change of observer.
* **Rotation.** Use the exact
  [CartesianRepresentation](https://docs.astropy.org/en/stable/api/astropy.coordinates.CartesianRepresentation.html)
  with three plain Quantity or Distance components of equal shape and identical unit
  object, no differentials and a plain aligned 3×3 float64 or integer array. Integer matrix elements
  must have magnitude at most 2^53. Each
  component may have stride 8 or 24 bytes. The packed layout described
  under spherical conversion also works. Astropy reads its cached xyz
  array for rotations and vector products. Rust reads that same array.
  Exact axis permutations with optional sign flips skip zero terms.
  Even the smallest nonzero tilt keeps the full matrix calculation.
  Matrix entries must be finite. Absolute finite values up to
  2^400 are accepted. A triple may contain quiet NaNs of one bit pattern.
* **Norm, dot and cross products.** Use separate components for a Rust norm.
  Astropy already reads packed norms directly and was faster in the
  [16.8-million-position comparison](benchmarks/development330/INITIAL.md).
  Dot and cross products also accept packed xyz arrays as for rotation.
  For binary operations supply another plain Cartesian
  representation of identical shape. The vectors can have different
  units. When either contains a Distance, the binary path requires
  both units to be among m, km, au, pc, kpc and Mpc. The bound of
  2^400 and one quiet NaN pattern apply across both vectors per row.
  Broadcasts, differentials, other packed layouts and extra
  instance attributes delegate to Astropy.
* **Wrapping.** The destination must be an exact Angle or Longitude with
  writable, contiguous storage. Supported units are degrees, radians and
  arcseconds. Use a scalar native float64 limit equivalent to 180° or 360°.
  The test uses the actual converted value. Let P be a full turn and
  L the limit minus P. For each finite element v, the rounded difference
  v − L must lie in [−P, 2P). Quiet NaNs are preserved. A full input
  scan precedes mutation. Small arrays, wider ranges, signaling NaNs,
  unsupported scalar limits and other cases use the original method.

## Scope and limits

The scope temporarily changes up to twelve class bindings in the process,
including [SkyCoord angular offsets](coordinates.md#angular-offsets)
and [fresh catalog matches](sky-search.md#first-match-on-large-catalogs). The
owning main-thread context selects Rust. Other threads use Astropy.
Nested scopes restore the original methods on exit, including after
exceptions, unless another caller has replaced them. Saved bound methods
can bypass routing. Reflection and concurrent class modification are
outside the compatibility claim. To force the reference, use
`with rastropy.use_backend("astropy"):` or set
`RASTROPY_DISABLE_ACCELERATION=1`.

See the [parity and proof record](benchmarks/development279/PROOF.md)
for the exact comparisons, tested failures, floating-point assumptions
and remaining gaps.
