# Solar and lunar positions at repeated times

For a catalog with many detections per exposure, use the same
[get_body interface](https://docs.astropy.org/en/stable/api/astropy.coordinates.get_body.html)
as Astropy. The direct route uses the built-in ephemeris for geocentric
Moon and Sun positions.

```python
import numpy as np
from rastropy.time import Time
from rastropy.coordinates import get_body

mjd = np.repeat([56686.27193256, 56686.60135619], 1024)
times = Time(mjd, format="mjd", scale="utc")
moon = get_body("moon", times)
print(moon.ra, moon.dec, moon.distance)
```

For an existing program keep its imports. Enter the observing scope
around the calculation. This also works with
[Astroplan's lunar illumination function](https://astroplan.readthedocs.io/en/latest/_modules/astroplan/moon.html)
when Astroplan was imported first.

```python
from astropy.coordinates import get_body
from astropy.time import Time
import rastropy

with rastropy.capture_dispatch() as calls:
    with rastropy.accelerate_observing(), rastropy.accelerate_time_scales():
        t = Time(mjd, format="mjd", scale="utc")
        result = get_body("moon", t)
print(calls)
```

The equivalent [script options](scripts.md) are
`--scope observing --scope time-scales --audit`. The time scope is
optional. Results are ordinary Astropy SkyCoord objects. Astropy can
make input times read-only during frame construction. Copy a clock
before editing it.

## Scope and delegation

See the [Astroplan illumination measurements](benchmarks/development270/README.md)
for clock state, peak memory and results on one public survey partition.

The [implementation](../src/rastropy/_bodies.py) uses the
[Rust two-part date index](../rust/src/epoch_rows.rs). It requires
ordinary unmasked Astropy or local Time arrays, one to three axes,
256 to 4,194,304 values, UTC, TAI, TT or TDB, aligned C-contiguous
native binary64 Julian date parts and at most 65,536 distinct pairs
covering at most half the rows. Dates must pass the
[date-word checks](benchmarks/development262/PROOF.md) and the
[time conversion calendar](../src/rastropy/time/_scales.py).
This requires Julian noons from 2,441,319 onward and a span below
32,768 days. The current ERFA calendar must accept midnight and noon
throughout the padded interval without a warning. Explicit time
corrections and arrays of observing sites delegate.

The direct route requires no location. In the scope an ordinary scalar
EarthLocation is allowed. The light-time iteration can then use the
actual Cartesian site positions if they have the time shape and units
of metres, agree by bits within each group and have
component magnitudes at most 100 million metres. The original frame
transform still uses all positions and velocities. Custom ephemerides,
planets and other unsupported cases keep Astropy's iteration.
Independent ERFA calls inside a fallback may still benefit from
`accelerate_observing`. Its fourth function, `moon98`, follows the
[same per-function cache policy](benchmarks/development262/PROOF.md)
as `epv00`. The two tables are separate. Reading or editing a returned
velocity field cannot change cached records.

Use a synchronous main-thread region with standard numerical controls
and the unmodified Astropy 7.2.4 and PyERFA 2.0.1.5 implementations.
The locked measurement profile uses NumPy 2.5.5. The scoped bindings
are process-visible until exit. An external replacement during the
scope is left intact. Do not change bindings, floating controls, leap
second tables, ephemeris settings, frame graph or inputs during a call.
Untrusted subclasses, arbitrary callbacks, introspection and stale or
manually constructed caches are outside the equivalence argument.

## Why the light-time loop can use a subset

1. Rust compares the bit patterns of both parts. Each original date
   has the label of its first equal pair. Hash collisions cannot merge
   unequal pairs. A second partition of the actual TDB scale must have
   exactly the same labels. Its representatives must match the sliced
   clock bit for bit. The direct route checks TT in the same way.
   The accesses populate the original scale caches in TDB then TT order.
2. In [Astropy's solver](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/solar_system.py)
   every group therefore begins with identical observation times,
   observer offsets and Earth positions. Assume deterministic,
   row-independent arithmetic and conversion on the admitted inputs.
   If the emitted dates agree at iteration k, the positions, distances
   and light times agree, hence so do the next emitted dates.
3. Every group contributes exactly one representative. The global
   `any` over the convergence predicate is unchanged by repeating a
   Boolean. All representatives advance together until Astropy stops.
   Solving each date to an independent stopping time would not establish
   this property.
4. The scope gathers the full packed ERFA records in original order
   and lets Astropy construct the final frame. The local route evaluates
   the geocentric frame on the same representatives and repeats its
   spherical components before building the full frame with the original
   observation time. No position is interpolated or rounded.

This conditional induction proves the grouping and stopping argument.
It assumes that vector length and storage alignment do not change
row arithmetic, and that the checked scales and site fields determine
the relevant state. Those assumptions are unproved in general. The
[differential tests](../tests/test_body_epochs.py) check observed bytes,
units, layouts, cache keys, mutability, observer state, warnings and
failures. The [ERFA tests](../tests/test_observing.py) exercise reuse,
permutations, signed zeros, malformed arrays and binding restoration.
The tests do not prove all-date parity, hidden library state, floating
exception history or equivalence under resource exhaustion.
