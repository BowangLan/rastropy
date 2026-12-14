# ICRS directions at repeated observation times

[Astropy's GCRS documentation](https://docs.astropy.org/en/stable/api/astropy.coordinates.GCRS.html)
describes the geocentric frame, observer position and velocity. The
reference here is the infinite-distance branch of
[Astropy 7.2.4's transform](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/builtin_frames/icrs_cirs_transforms.py)
and its [atciqz helper](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/builtin_frames/utils.py).
It uses the fixed solar deflection limiter `1e-6`. Replacing the whole
calculation with [ERFA atciqz](https://github.com/liberfa/erfa/blob/v2.0.1/src/atciqz.c)
would call `ldsun` with a distance-dependent limiter near the Sun.

## Accepted inputs

* Standard, unmodified Linux numerical stack with the [observing
  checks](../development262/PROOF.md), default NumPy error handling,
  main thread, built-in solar ephemeris, standard astrometry provider and
  registered ICRS to GCRS edge. This build targets Astropy 7.2.4,
  PyERFA 2.0.1.5 with ERFA 2.0.1 and NumPy 2.4.6 or 2.5.5.
* Exact ICRS unit-spherical positions entering the position transform,
  without a differential. Plain finite native float64 angle values in
  degrees or radians, aligned and C contiguous. Source, GCRS destination
  and observation times have identical shapes, rank 1–3 and 256 to
  4,194,304 elements. Time is an ordinary unmasked Astropy or local Time
  in UTC, TAI, TT or TDB with no attached location.
* Cartesian observer position and velocity with ordinary components.
  Each vector is either scalar or a native float64 array matching the time
  shape. For each position and velocity component every row must have
  the same bits as its group's first row. The fixed-observer benchmark
  wheel admitted only scalar vectors. The site extension described below
  also checks array-valued vectors.
  Component bounds in the frame's units are 100,000,000 m and 100,000 m/s.
  ERFA must produce identity BPN matrices. The native check further bounds
  the Sun distance to 0.5–1.5 au, speed to 0.01 c and inverse Lorentz
  factor to 0.99–1. Sun and direction squared lengths must be 0.99–1.01.
* Each TT and TDB pair must independently pass the
  [two-part date checks](../development262/PROOF.md). At most 65,536
  distinct pairs and at most half as many as detections, with identical
  first-occurrence labels in both scales.

Other inputs use the original position transform. An observing scope can
still reuse Earth positions on that path. Astropy retains its finite
difference algorithm for velocities. An individual position from that
stencil may independently qualify.

## Conditional argument

1. **Partition.** The Rust date map compares both words as bits. By
   induction on the processed prefix, every repeated key gets the label
   of its first row and every new key the next unused label. Equal label
   arrays in TT and TDB imply identical first indices and equality of all
   four words within each group. A separate TDB correction that splits
   a TT group causes delegation. No elapsed-time tolerance is used.
2. **Observer.** Assume deterministic row-local EPV00 and APCS on the
   admitted range, with unchanged numerical controls. The four date
   words of each row agree with those of its representative. Scalar
   observer components broadcast. For arrays a separate scan verifies
   equality of all three position and all three velocity words per group.
   Consequently each row has the same APCS arguments as its representative.
   Thus the selected Earth vectors and astrometric
   fields equal those from independent evaluations. Each detection keeps
   its own direction and receives its own group's fields. No interpolation
   or averaging occurs.
3. **Direction.** With unit direction `p`, Sun-to-observer unit vector `e`,
   distance `r`, velocity `v` in units of c and inverse Lorentz factor `b`,
   set `g = ERFA_SRS / r`. Specializing
   [ld](https://github.com/liberfa/erfa/blob/v2.0.1/src/ld.c) to one
   solar mass and `q = p` gives
   `n = p + (g / max(dot(p,p+e),1e-6)) * cross(p,cross(e,p))`.
   With `s = dot(n,v)`, [ab](https://github.com/liberfa/erfa/blob/v2.0.1/src/ab.c)
   normalizes `b*n + (1 + s/(1+b))*v + g*(v-s*n)`. The
   [Rust implementation](../../../rust/src/apparent.rs) keeps those
   scalar groupings and the original summation order. Identity BPN on
   finite inputs leaves values unchanged. Starting with positive zero,
   as in ERFA's matrix product, also canonicalizes exact negative zeros
   under round-to-nearest. The [license and attribution](../../../src/rastropy/THIRD_PARTY_NOTICES.txt)
   accompany the package.
4. **State.** Input representations, time conversions, spherical-to-vector
   and inverse conversions, angle wrapping, output representation and frame
   construction stay in Astropy and ERFA. The direct local SkyCoord path
   requires the sole canonical transform and no extra attributes. It builds
   the generic frame once, preserving the observation time's format cache.
   Inside `accelerate_observing()` only the registered edge's function is
   wrapped in addition to the three ERFA bindings. The same edge and
   composite objects remain registered. Exit restores owned functions
   even on exceptions and preserves a user's replacement.

## What the tests establish

[The differential suite](../../../tests/test_apparent.py) compares bytes,
classes, layout, units, cache keys, observer state, repeated calls, edits,
warnings and selected exception types and text. It checks custom callbacks,
thread and context isolation, exceptional exit, altered TT/TDB corrections,
the half-distinct cutoff and motion. Four sets of 65,537 directions compare
the native result byte-for-byte with ERFA ld, ab and rxp, including
the Sun's center, both sides of the limiter, signed zeros and poles.
[Rust tests](../../../rust/src/apparent.rs) reject malformed contexts and
labels before returning a result. [Buffer tests](../../../tests/test_native_buffers.py)
exercise the private NumPy boundary.

The partition and algebra arguments depend on the hypotheses above.
Byte equality on the tested builds is empirical. Compiler contraction,
different ERFA builds, all rounding paths, sticky flags, traps, errno,
allocation failure, every internal cache, tracebacks, arbitrary subclass
or monkeypatch behavior and concurrent mutation remain unresolved. Use
synchronous scopes, without interleaving async tasks. Reflection can see
the wrappers. The local SkyCoord class retains distinct identity and
pickle representation. No result here establishes population coverage.

## Ground-based observing

[Astroplan 0.10.1](https://github.com/astropy/astroplan/blob/v0.10.1/astroplan/constraints.py#L503-L505)
computes the angle from the observer's Sun to the targets. Even a
stationary observatory has time-dependent GCRS position and velocity.
The extra observer comparison works in blocks of 65,536 detections.
It checks the actual supplied numbers, without inferring an observer
from a telescope name or treating equal timestamps alone as sufficient.
A one-bit change in the last row, including a zero sign change, forces
the original position transform.

The [optional integration test](test_astroplan.py) uses Astroplan's
unmodified solar constraint with two terrestrial sites and 513 targets.
It checks masks, the missing-bounds failure, warnings, source positions,
time arrays and cache keys. This is a constraint comparison, separate
from a complete observing schedule and from the geocentric timing study.

```sh
uv run --locked --no-sync --with numpy==2.5.5 --with astroplan==0.10.1 \
  --with matplotlib==3.10.9 python -m pytest -q docs/benchmarks/development263/test_astroplan.py
```
