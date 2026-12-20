# EarthLocation.from_geodetic

[How to use it](../../coordinates.md#earth-fixed-positions) ·
[Scope and admission](../../../src/rastropy/coordinates/_geodetic.py) ·
[Rust](../../../rust/src/geodetic.rs) ·
[Public API tests](../../../tests/test_geodetic.py) ·
[File and registry tests](../../../tests/test_geodetic_examples.py)

## What changes

The original [Astropy classmethod](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/earth.py#L287-L332)
wraps the longitude, validates latitude, chooses a model, constructs a
geodetic representation, converts through ERFA, and returns a structured
quantity in the height unit. The Rust route computes the three Cartesian
components directly. It validates the units, domain and invocation before
returning a new result. Both routes return Astropy's class with its usual
inverse transformation, slicing, mutation and serialization methods.

The [observatory registry](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/sites.py#L107-L129)
calls the method once per entry. Applications include preparing terrestrial
observers for [Astroplan](https://astroplan.readthedocs.io/en/stable/getting_started.html)
and determining the observer location in [SunPy GONG maps](https://github.com/sunpy/sunpy/blob/v8.0.1/sunpy/map/sources/gong.py#L143-L145).
These examples motivate a method, without estimating its frequency.

## Conditions for the Rust route

* A main-thread `rastropy.accelerate_geodetic()` scope with acceleration
  enabled. Look up `EarthLocation.from_geodetic` inside it. The
  `rastropy.coordinates` export is the same class. A previously bound
  method retains its original behavior. Subclasses and foreign contexts
  call the original implementation. Exit restores the descriptor unless
  another owner has replaced it.
* CPython 3.12 on little-endian Linux x86-64, Astropy 7.2.4, NumPy 2.5.5,
  PyERFA 2.0.1.5 and ERFA 2.0.1. The build requires nearest rounding,
  gradual underflow and masked traps. The standard NumPy error policy
  is required. The first eligible call probes the local math against
  ERFA for eight positions per ellipsoid. Only the Boolean result of
  that test is cached.
* Numeric degrees and metres, or exact Astropy `Quantity` inputs with
  only their unit state, in degrees or radians and metres or kilometres.
  Accept binary64 scalars, Python integers with magnitude at most 2⁵³
  and aligned native float64 arrays without dtype metadata. Use 0D
  scalars or 1D vectors of 1 through 2²⁴ elements. Non-singletons must
  agree in length. A 1D singleton keeps a length-one output axis when
  mixed with scalars. Strided inputs are packed before entering Rust.
* After conversion to degrees and metres the finite bounds are
  −360 through 360 longitude, −90 through 90 latitude, and −100,000
  through 100,000,000 height, inclusive. Delegate nonzero magnitudes
  below 10⁻¹²⁰ in each of these units. Both signs of zero are supported.
* WGS84, GRS80 or WGS72, including the current default if omitted or
  `None`. Check the selected class, model parameters, component
  constructors, accessors and conversion bindings. Allow no enabled
  equivalencies other than the standard redshift identity registered
  on cosmology import.

Use ordinary, unmodified libraries, stable inputs and a synchronous
scope. When a check fails, leave the original arguments with Astropy,
including invalid units, out-of-range latitudes and mismatched shapes.
A rejected Rust attempt discards its private allocation. There is no
in-place write to the input.

## Mathematical contract

Let λ denote the wrapped east longitude, φ the geodetic latitude, h
height in metres, a equatorial radius and f flattening. Use radians
after the degree conversion. The prime vertical radius and Cartesian
coordinates have the following form.

```text
q = (1 − f)²
N = a / sqrt(cos²φ + (q sinφ) sinφ)
X = ((N + h) cosφ) cosλ
Y = ((N + h) cosφ) sinλ
Z = (N q + h) sinφ
```

The order of products follows the [ERFA geodetic calculation](https://github.com/liberfa/erfa/blob/v2.0.1/src/gd2gce.c)
with the [standard model parameters](https://github.com/liberfa/erfa/blob/v2.0.1/src/eform.c).
Rearranging the denominator with a trigonometric identity can change
the low bits. The kilometre case does the calculation in metres and
multiplies each result by 0.001.

**Proved for the specified models.** [The short checks](prove.py)
reject counterexamples to 14 claims about the indexing and geometry.
For the allowed shapes, scalar broadcasting stays in bounds, each
component has a unique in-bounds write, and all slots are covered. The
address in the dense array equals the structured field offset. For real
sines and cosines satisfying the unit-circle identities, the denominator
is strictly positive, its algebraic forms agree, and the zero-height
point lies on the ellipsoid. Further checks cover the binary64 grid
at 180 degrees, the two-stage wrap predicate, the shared rounded sum,
the half-turn tie and both signs of zero.

[Five slower floating-point checks](binary64.py) split the full degree
interval into five exhaustive cases, including both zeroes. Each case
must be satisfiable. With nearest-even binary64 addition and subtraction,
the optimized wrap and the modeled two passes give identical bit patterns.
The model includes a free Boolean for a negative value elsewhere in the
array. This matters because an active second pass can change −0 to +0.
The branch predicate for each element also agrees. Taking the disjunction
therefore gives the same batch decision.

The model assumes that floor division by 360 picks the quotient interval
from the rounded numerator and preserves the sign of a zero numerator.
It does not prove NumPy's ufunc implementation, unit conversions,
elementary functions, compiler behavior, Python bindings or validity of
a borrowed buffer. The real arithmetic results alone do not establish
a floating-point error bound.

## Tested behavior and gaps

* [The reproducible screen](differential.py) compares 4,800,000 positions
  in 24 model/unit combinations and 1,296 ordered boundary pairs.
  It requires Rust dispatch, identical bytes, warnings and array views.
  The pairs also compare protocol-5 pickle bytes. All matched locally.
* Public API tests additionally compare numerical and geodetic views,
  class, unit, model, dtype, strides, flags, base ownership, memory
  sharing and input state. They change x through a view, rename a
  location, change metadata and switch ellipsoids, then check that a
  prior copy is independent. Failures compare exception type, message,
  context and cause types, and ordered warning categories and messages.
  Tests include disabled and nested scopes, fresh processes, method
  replacement, registry aliases and mutation of the selected model.
* [Upstream replays](upstream.py) compare sorted test IDs, phases,
  outcomes and expected-failure markers in separate processes. The
  installed Astropy selection had 197 passes and 7 expected failures
  in each arm, with 10 remote cases deselected. All 36 Astroplan
  observer tests passed in both arms using a local registry cache.
  Only the scoped arm may dispatch to Rust. These are finite selections.
  Outcome parity does not compare every assertion value or warning.
* The file examples reproduced identical ECSV bytes for 113 observatories
  and FITS bytes for 17,061 to 4,076,144 LAT intervals. Interpreting
  geographic columns on WGS84 is a modeling assumption. Agreement with
  Astropy is independent of its suitability for a particular orbit study.

There is no general proof of bit identity for platform sine, cosine,
square root or every future dependency build. A probe can miss a
discrepancy. Unsupported cases include interference during a call,
modified internals before import, unobserved monkeypatches, external
writes to buffers, memory exhaustion and temporary descriptor or
traceback identity. If an application depends on those details, use
the unmodified class outside the scope.

## Repeat locally

From the repository with the [locked uv environment](../../../README.md#install-with-uv)
and Rust extension built, use the following commands. The last check
can take several minutes. A solver timeout is an unresolved result
and exits with an error.

```sh
study=docs/benchmarks/development363
export PYTHONPATH="$PWD/src:$PWD"
uv run --locked python -B -m pytest -q tests/test_geodetic*.py tests/test_native_buffers.py
uv run --locked python -B "$study/differential.py"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/binary64.py"
```

The [parity workflow](../../../.github/workflows/ci.yml) also runs
the short checks and both upstream replays with remote downloads
disabled inside the test processes.
