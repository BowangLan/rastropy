# Collecting measurements with units

When a catalog or list of spectra already contains individual Astropy
`Quantity` objects, a context can speed up their conversion to one array.
It also works with references imported before Rastropy. The unit registry
and Quantity class are shared with Astropy.

```python
import numpy as np
import astropy.units as u
import rastropy

fluxes = [0.2 * u.Jy, 150 * u.mJy, 0.33 * u.Jy]
with rastropy.accelerate_quantities() as scope:
    catalog = u.Quantity(fluxes)
    matrix = np.stack([catalog, catalog], axis=1)

np.testing.assert_array_equal(catalog.value, [0.2, 0.15, 0.33])
assert catalog.unit is u.Jy
assert matrix.shape == (3, 2) and scope.restored
```

If you have a numeric array and one unit, keep the array together.
Constructing a scalar object per element is expensive. For example
`u.Quantity(values, u.mJy).to(u.Jy)` already converts an entire array.
The [benchmarks](benchmarks/development219/REPORT.md) compare these input
representations separately.

## Creating individual measurements

The [Astropy, default and scalar comparison](benchmarks/development379/README.md)
shows the cost of each step. Making and collecting 4,096 right
ascensions took 12.13 ms, 6.15 ms and 4.67 ms respectively.
For a prepared NumPy column, one unscoped Astropy call was faster.

If the next step needs a separate object for each measurement, the
`scalars=True` option also handles the numbers themselves. For example,
compare the same list of sky positions before and inside the scope.

```python
from astropy import units as u
import rastropy as rt

values = [12.8, 23.75, -0.0]
original = [u.Quantity(v, u.deg) for v in values]

with rt.accelerate_quantities(scalars=True):
    points = [u.Quantity(v, u.deg) for v in values]

for expected, actual in zip(original, points, strict=True):
    assert actual.unit is expected.unit
    assert actual.dtype == expected.dtype
    assert actual.value.tobytes() == expected.value.tobytes()
```

Use one block around the loop. Each result is an Astropy `Quantity`
over its own writable, zero-dimensional array. The default scope
continues to use the Astropy scalar constructor. If you want one array
instead, pass all the values to `u.Quantity(values, u.deg)` at once.

The new [Rust constructor](../rust/src/quantity_scalar.rs) accepts a
positional number and an optional unit, including `unit=`. Leave all
other options at their defaults. It handles exact Python floats, NumPy
float32, float64, complex64 and complex128, and Python or NumPy integers
in the closed interval from −2⁵³ to 2⁵³. Astropy promotes those integers
to float64. Booleans, arrays, subclasses, custom units with special
behavior and other signatures use the original implementation or the
existing collection path. Checking for an eligible call adds overhead.

Ordinary unit objects can take the fast path once Astropy has populated
their physical type. A short alphanumeric ASCII name such as `"deg"`
must match an enabled unit in the live registry. Unknown, compound and
special spellings go through Astropy. The two scalar audit reasons are
`scalar` and `scalar unit name`.

The scalar path checks for Linux, little-endian CPython with the GIL,
Astropy 7.2.4 and the pinned Python/NumPy pairs 3.11/2.4.6, 3.12/2.5.5
or 3.13/2.5.5. See the [guards](../src/rastropy/_quantity_scalar.py),
[differential tests](../tests/test_quantity_scalars.py) and
[proofs and limits](benchmarks/development379/PROOF.md).

## Collecting pairs of sky coordinates

The [observed ZTF comparison](benchmarks/development342/README.md) includes
the previous scope and vectorized Astropy. If `points` already holds one
two-element degree Quantity per position, the scope also accelerates
explicit unit requests.

```python
with rastropy.accelerate_quantities():
    angles = u.Quantity(points, unit=u.rad)
```

Use the [catalog example](../examples/ztf_positions.py) to compare all
three routes from the same file. The [copy and conversion checks](benchmarks/development342/PROOF.md)
explain how the implementation preserves two different rounding steps.

## Iterating over measurements

When your program needs individual objects, keep iteration inside the
scope. The iterator remains lazy, so a loop can stop early.

```python
positions = u.Quantity([[2., 3.], [4., 5.]], u.deg)
with rastropy.accelerate_quantities():
    points = list(positions)
    points[0][0] = 6 * u.deg
    angles = u.Quantity(points, unit=u.rad)
assert positions[0, 0] == 6 * u.deg
```

For ordinary native float32 and float64 Quantities, each yielded row
shares memory with its input. Iteration over a one-dimensional array
produces independent scalar Quantities. The native path reads the live
unit for each element. Adding column metadata causes later elements
to use Astropy. The environment switch is read when the iterator is
created. The active scope, execution context, thread and backend are
checked at each step. An iterator kept beyond scope exit continues
through Astropy. Dispatch auditing records one `Quantity.__iter__`
event per native result. The scope's collection counters exclude rows.

## Scope and limits

The scope temporarily wraps the original constructor, iterator and NumPy
dispatch method of Quantity. Use it on the main thread. The owning context and copies
on that thread can accelerate until it exits. Other contexts use Astropy.
The class bindings themselves are process-wide and visible to reflection.
Scopes are single use and cannot nest. Exit restores the original descriptors
even on an exception, unless a third party replaced one. In that case exit
preserves the foreign replacement, restores the other owned descriptors and
raises an error. Avoid concurrent modification of inputs, classes or units.

* The collection path takes a built-in list or tuple of 2 to 2,000,000
  plain quantities. You can give the output unit as a positional argument
  or with `unit=`, including strings such as `"rad"`. The constructor
  also accepts the `value=` form, copy, order, ndmin, subok false and
  ordinary keyword floating dtypes. The fast path stacks in the first
  measurement’s unit, applies NumPy layout and dtype choices, then uses
  Astropy to convert to the requested output unit. Other constructor
  signatures can still benefit from an accelerated inner stack. The NumPy
  calls include `stack`, `concatenate`, `hstack`, `vstack` and `column_stack`.
  Ordinary integer axes are supported for stack and concatenate. Explicit
  dtype, casting and output arguments on those NumPy calls go to Astropy.
* Each input must have exactly the same nonempty shape, at most six
  dimensions, a canonical native float32 or float64 dtype, aligned C-order
  storage and only ordinary unit state. Scalars are eligible. The size
  bound is 32 million values. No mutable input is retained after the call.
* For a shared unit the values can be copied directly. For different
  units the [adapter](../src/rastropy/_quantity_scope.py) accepts a
  bounded selection of ordinary built-in units and scale factors.
  Astropy supplies the conversion to the first unit. Examples include
  Jy and mJy, degrees and arcseconds, and meters and kilometers.
  Unsupported unit conversions, equivalencies, mixed dtypes, masked arrays,
  subclasses, unusual layouts and potentially exceptional scaling use the
  reference code.
* The collection and iteration paths target Astropy 7.2.4 and NumPy 2.5.5.
  Use `rastropy.capture_dispatch()` to observe the `Quantity.stack` and
  related events. The scope also counts accepted and declined attempts.
  One public call can trigger several NumPy operations. To force the
  reference, use `rastropy.use_backend("astropy")` or set
  `RASTROPY_DISABLE_ACCELERATION=1`.

See [tests](../tests/test_quantity_collection.py), [proof obligations](benchmarks/development219/PROOF.md)
and [measured results](benchmarks/development219/METRICS.md).
