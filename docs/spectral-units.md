# Converting wavelengths and flux densities

Use `rastropy.accelerate_spectral()` around existing Astropy or Specutils
operations on large arrays. The context recognizes the numerical
converter selected by Astropy, including when an equivalency is enabled
globally. Existing Quantity classes, unit objects and imports are shared.

```python
import numpy as np
from astropy import units as u
import rastropy

wavelength = np.linspace(3600, 9800, 8192) * u.AA
flam = u.erg / u.s / u.cm**2 / u.AA
flux = np.full((512, wavelength.size), 1e-17) * flam

with rastropy.capture_dispatch() as calls, rastropy.accelerate_spectral():
    density = flux.to(u.Jy, equivalencies=u.spectral_density(wavelength))
    frequency = wavelength.to_value(u.Hz, equivalencies=u.spectral())

assert density.unit is u.Jy and density.shape == flux.shape
assert frequency.shape == wavelength.shape
print(calls)
```

Here the shared wavelength grid lets Rust compute the density conversion
factor once per pixel column. The short float64 wavelength conversion
uses Astropy. For a Specutils `Spectrum` with a wavelength axis in
Angstrom, put `spectrum.with_flux_unit(u.Jy)` in the same context.
This also runs Specutils' own copying and uncertainty handling.

## Supported routes

* The current scope targets CPython 3.12, Astropy 7.2.4 and NumPy
  2.5.5 on little-endian machines with the Rust extension and
  round-to-nearest mode. The tested system was x86-64 Linux.
* Ordinary native, aligned, C-contiguous float32 and float64 data,
  one to six dimensions, from 4,096 through 67,108,864 values.
  Float64 reciprocal conversions that first divide by a nonunit
  scale need at least 1,048,576 values. Float32 formulas require
  promotion at the first operator after scaling.
* The ten `spectral()` pairs cover wavelength, frequency, energy and
  two kinds of wave number. Selected `spectral_density()` callbacks
  cover energy and photon fluxes, luminosities and surface brightness.
  They require an ordinary float64 axis already in Angstrom or Hz,
  as required by the selected callback. Its shape must be a nonempty
  suffix of the data shape. A one-dimensional axis can serve many
  spectra. Nonfinite or out-of-range inputs, zero denominators, and
  unsupported dtypes or converters retain reference evaluation.
* Ordinary scaling, same-unit views, unit parsing, registry lookup,
  class and metadata construction, Doppler handling and custom
  equivalencies stay with Astropy. For exact guards and remaining
  obligations see the [validation notes](benchmarks/development234/PROOF.md).

The scope temporarily replaces `UnitBase.to` on the original class.
Other threads can see the changed binding. Only the active main-thread
context uses the accelerated route. A saved bound unit conversion method
continues to run Astropy. Use synchronous scopes with fixed inputs,
registries and class methods. Nested contexts restore the outer state on
exit, including exceptional exits. Use `rastropy.use_backend("astropy")`
or `RASTROPY_DISABLE_ACCELERATION=1` for a reference comparison.

Input size and pipeline composition matter. The [DESI study](benchmarks/development234/REPORT.md)
measured a gain on the largest prepared frequency conversion. It found
no reliable speed improvement for the complete FITS read and conversion.
Check your own workflow before enabling this scope by default.
