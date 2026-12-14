# Formatting catalog positions

Use the local `SkyCoord` for automatic batch formatting, or wrap existing
Astropy calls in a short context. Both routes preserve the public call
syntax and use Astropy for unsupported inputs. This feature requires the
Rust extension built from this tree. See the
[release build instructions](../README.md) and
[archived wheel instructions](benchmarks/development233/REPRODUCE.md).

```python
import numpy as np
from rastropy.coordinates import SkyCoord

ra = np.linspace(10, 11, 2048)
dec = np.linspace(-28, -27, 2048)
catalog = SkyCoord(ra, dec, unit="deg")
targets = catalog.to_string("hmsdms", sep=":", precision=2)
assert targets[0] == "00:40:00.00 -28:00:00.00"
```

For existing Astropy objects, including objects built by other packages,
the context enables both `SkyCoord.to_string` and `Angle.to_string`.

```python
from astropy.coordinates import SkyCoord
import rastropy

positions = SkyCoord(ra, dec, unit="deg")
with rastropy.capture_dispatch() as calls, rastropy.accelerate_coordinate_formatting():
    labels = positions.to_string("hmsdms", sep=":", precision=2)
    degrees = positions.dec.to_string(decimal=True, precision=6)
assert labels == targets
print(calls)
```

A one-dimensional coordinate array produces a list of strings. A
multidimensional coordinate array produces a Unicode array with the
input shape. Angle arrays produce Unicode arrays. Scalar behavior
comes from Astropy. Decimal precision counts digits after the decimal
point. In `hmsdms` it counts fractional seconds of time for right
ascension and fractional arcseconds for declination. Rounding can
carry across minutes and hours. Preserve full precision coordinates
and survey identifiers for scientific calculations and joins. Even at
the same printed width, rounded labels matched just 1,993 of 8,192
`SDSS_NAME` values in a [real example](benchmarks/development233/raw/consumers.json).

## When it runs

* Astropy 7.2.4, NumPy 2.5.5, little-endian native build with ordinary
  nearest rounding. The measurements use CPython 3.12.16 on x86-64 Linux.
* From 128 to 4,194,304 elements. Ordinary float32 or float64
  angles, latitudes and longitudes. Standalone angle inputs need
  C-contiguous storage. Sky coordinates can be strided. Supported frames
  are ICRS, Galactic, FK4 and FK5 with spherical or unit-spherical data
  and no motion differentials.
* `decimal`, `dms` or `hmsdms`, default precision or 0–12 places, one
  to three fields, Boolean sign and padding flags, built-in generic,
  Unicode or LaTeX output and short separators. Examples of supported
  units include degree, hour angle, radian, arcminute, arcsecond and mas.
  The converted value must be signed zero or have magnitude in
  [10⁻¹², 36,000]. The [detailed conditions](benchmarks/development233/PROOF.md)
  include further limits on units, conversions, warning filters and types.

The context temporarily changes methods on the original classes. The
change is visible to other code inspecting those classes. Only calls in
the owning main-thread context are accelerated by the wrappers. Previously
saved bound methods keep their original implementation. Use a synchronous
scope without concurrent changes to classes, units, warning filters or
input buffers. Nested scopes and exceptions restore the previous bindings
when the outer context exits. A third party's replacement is left intact.
Set `RASTROPY_DISABLE_ACCELERATION=1` to request the reference path.

On the measured platform even finite positions can produce a NumPy
`RuntimeWarning` during Astropy's own formatting. The default warning
is retained. Strict warning or exception policies can send the whole
call to Astropy. Warning equivalence on other runtimes remains open.
See the [measured results](benchmarks/development233/REPORT.md) and
[scope of validation](benchmarks/development233/PROOF.md).
