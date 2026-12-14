# Lomb–Scargle period searches

Wrap an existing Astropy search in `rastropy.accelerate_lomb_scargle()`.
Use this for regular frequency grids, particularly Fourier fits with
multiple harmonics. The original classes also work when imported before
Rastropy. The scope requires Astropy.

```python
import numpy as np
from astropy import units as u
from astropy.timeseries import LombScargle
import rastropy

rng = np.random.default_rng(42)
time = np.sort(rng.uniform(0, 90, 4096)) * u.day
phase = 2 * np.pi * time.to_value(u.day) / 3.25
flux = (np.sin(phase) + 0.2 * np.cos(2 * phase) + rng.normal(0, 0.1, len(time))) * u.mJy

ls = LombScargle(time, flux, nterms=2)
with rastropy.accelerate_lomb_scargle():
    frequency, power = ls.autopower(
        minimum_frequency=0.1 / u.day, maximum_frequency=5 / u.day
    )
    best_period = 1 / frequency[power.argmax()]
```

With Lightkurve, the same context covers an existing
`lc.to_periodogram(frequency=frequency, ls_method="fastchi2", nterms=2)`.
Its default amplitude normalization differs from Astropy's standard power.
Choose the model and search window for the science case. The method
accelerates a calculation and cannot determine whether the strongest
peak is physical or an alias.

## What runs where

Astropy validates units, times, uncertainties, method selection and
frequency spacing. Its `fast` and `fastchi2` algorithms can use Rust
to distribute data onto an FFT grid. Astropy's original FFT and phase
corrections still run. For eligible `fastchi2` calls Rust constructs
normal equations in batches for up to eight harmonics. NumPy solves
each system with LAPACK and evaluates the final inner products.
The returned values follow the same standard, model, log and PSD
normalizations. Scientific output still includes the approximation
of the chosen FFT method.

* The grid helper accepts four interpolation points, 256 to 4,194,304
  samples, 4 to 8,388,608 cells, float64 coordinates and float64 or
  complex128 signal buffers. Buffers are native, aligned, contiguous
  vectors. Invalid coordinates, magnitudes over 10¹⁰⁰ and positive
  grid coordinates smaller than 10⁻³⁰ delegate.
* The batched solve accepts 1–8 harmonics, 32 to 4,194,304 samples
  and 256 to 1,048,576 frequencies. The packed table of Fourier sums
  may contain at most 16,777,216 doubles. Matrix blocks have at most
  8,192 frequencies and 1,048,576 matrix entries. These are separate
  limits. Additional FFT work arrays can be large.
* After Astropy strips units, require ordinary contiguous aligned
  1D arrays, native float64 times, float32 or float64 measurements
  and optional matching uncertainty vectors. Require finite values
  of magnitude at most 10²⁰ and errors above 10⁻¹⁵. The starting
  frequency and step must be positive float64 values no larger than
  10⁸. Use the default FFT options. Other inputs use the reference
  solve. The grid helper has its own checks and can still run.
* Nonfinite, singular and floating-point failures in a candidate
  batch replay the original method. Other algorithms, irregular
  frequency handling, model fitting at a chosen frequency and
  false-alarm probabilities remain Astropy's.

The main-thread context temporarily replaces an entry in Astropy's
private method table and the grid helper. The context restores both
on exit and leaves intervening external replacements intact.
Other threads delegate. Use the ordinary NumPy error policy. A
`rastropy.use_backend("astropy")` context or
`RASTROPY_DISABLE_ACCELERATION=1` selects the reference. To check
routing, wrap a search in `with rastropy.capture_dispatch() as calls:`
and inspect `calls` afterwards. A grid count can include preparation
work for a batch that subsequently delegated.

The guarded build targets little-endian CPython 3.12 with Astropy
7.2.4 and NumPy 2.5.5. Validation used x86-64 Linux. Avoid concurrent
input mutation or class replacement and do not assume equivalence on
different BLAS builds. See the [Kepler study](benchmarks/development237/REPORT.md),
[proof limits](benchmarks/development237/PROOF.md) and
[replay instructions](benchmarks/development237/REPRODUCE.md).
