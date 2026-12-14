# Cached sky matching and its parity obligations

The reference is Astropy 7.2.4 on the CPython 3.12.16, Linux x86-64
build in the [recorded benchmark environment](raw/match_mutable-super.json).
It uses NumPy 2.5.5 and SciPy 1.18.1. The API is described in the
[Astropy matching documentation](https://docs.astropy.org/en/stable/api/astropy.coordinates.match_coordinates_sky.html).
The installed version, including its exact failure behavior, is the oracle.
The current online documentation can describe later releases.

## What is covered

The [method](../../../src/rastropy/coordinates/__init__.py) on a local
SkyCoord and the [public function](../../../src/rastropy/coordinates/matching.py)
accept Astropy arguments. The new path applies to a cached sky match only.

* Both inputs are exact Astropy or Rastropy SkyCoord objects in the same
  built-in ICRS or Galactic frame with an empty self-transform. Both use
  plain UnitSphericalRepresentation, no differentials and no extra frame
  attributes. Longitude and Latitude have aligned contiguous native float64
  storage without dtype metadata. Units must be the standard radian, degree,
  arcminute, arcsecond, milliarcsecond or hour angle objects.
* The query is scalar or one-dimensional, possibly empty. The catalog is
  one-dimensional with at least 2,048 entries. The rank is a built-in
  integer from 1 to 8. A nonempty string key already points to an exact,
  nonperiodic, uncustomized three-dimensional SciPy KDTree of matching length.
* Default NumPy error settings, normal floating point control state and
  unchanged library code are assumed. Several key callables and versions
  are checked directly. This does not detect every possible runtime patch.
  Catalog angles must pass the native finite check or have a current proof
  from immutable storage. Nonfinite queries still use the reference ERFA
  conversion and the explicit NaN failure.
* Inputs are valid initialized arrays with no concurrent writes, object
  surgery, unsafe stride tricks or externally mutated native buffers.
  There is sufficient memory. The general fallback uses the installed
  reference. Subclasses, unsupported versions, custom frames, rank errors,
  distances, malformed caches, disabled acceleration and uncached calls
  have selected differential coverage only.

## Conditional equivalence arguments

1. **Classification.** Each IEEE 754 binary64 word has an 11-bit exponent.
   The word represents infinity or NaN exactly when all exponent bits are
   set. The [Rust reduction](../../../rust/src/sky_search.rs) masks only
   those bits and intersects the per-element booleans. Starting at true,
   its invariant after each prefix is that every word in that prefix is
   finite. Both arrays must have equal length. The check makes no floating
   point operation on signaling NaNs. Alignment and contiguity precede
   slice use and the GIL stays held during the borrow. This argument
   assumes valid Rust/NumPy memory contracts and correct code generation.
2. **Immutable reuse.** A hit requires the same tree and the same two
   exact bytes objects, each backing an entire contiguous native float64
   array. Since the full byte length is occupied, a valid view cannot
   shift its starting offset. The exponent tests therefore have unchanged
   operands. Changing either bytes object forces another scan. A read-only
   flag on mutable storage is insufficient. The weak tree key does not
   keep the tree alive. The two backing objects can remain live while an
   external owner holds the tree. No public cache entry is added.
3. **Unit and geometry.** For an ordinary unit-sphere direction the
   Cartesian output is dimensionless. The supported angular scales to
   radians are at most one, and finite valid directions cannot cause an
   invalid trigonometric operation. Skipping the temporary catalog
   conversion for its unit leaves the geometry untouched. A stale tree
   can still arise after an edit. Both implementations use the existing
   search points and compute angular separation from the currently indexed
   positions. There is no automatic reindexing.
4. **Neighbor order.** The frame transforms are identities on this domain.
   Both routes convert the query with ERFA's s2c and supply the same
   three components in row order to the same KDTree.query with the same
   rank. For rank greater than one both take the last column. Thus under
   deterministic SciPy execution and identical query values, ties select
   the same row, including repeated coordinates and self-matches. There
   is no assumption that the smallest index breaks a tie.
5. **Results.** The selected angles are passed to Astropy's own
   angular_separation in catalog-first order. The result is constructed
   as an Angle in degrees. The distance is the dimensionless chord from
   SciPy. Index and distance arrays are reshaped to the original query
   shape. The separate angle construction also preserves the reference
   single-element angle for a scalar input. The named tuple is Astropy's
   CoordinateMatchResult. Bit equality of all intermediate conversions,
   layouts and user-visible exceptions is an empirical obligation.

## Observed evidence

[Focused tests](../../../tests/test_sky_match.py) compare values byte
for byte and check classes, dtype, units, strides, flags, base type,
input bytes, warning sequences, exception types and arguments. Tests
inspect cache key order, representation contents, tree data, index ordering,
bounds, size, identity on repeated use, deletion, recreation and release.
Cases include duplicated poles, longitude wrap, scalar and empty queries,
mixed units, disabled acceleration, unsupported ranks and edits to
nonfinite values, including an unselected row that can still trigger a
reference warning. [Native buffer tests](../../../tests/test_native_buffers.py)
include unaligned and read-only storage.

The [additional comparison](differential.py) checked 161,648 query
positions in 1,792 accelerated calls. It exhausted all 256 assignments
of four labeled blocks of 512 rows to four equatorial quarter-turn
directions, querying occupied directions at ranks 1, 2, 4 and 8.
It also compared 384 seeded catalogs before and after an edit and
checked 24 newly built caches. The finite enumeration establishes
agreement for those enumerated observations on this build. It leaves
other positions, ranks, machines and states unproved.

[Upstream execution](upstream.py) collected the same 33 matching tests
twice. The second copy changed only the coordinates import. This checks
integration, including delegated calls. The 32 [audit tests](test_verify.py)
exercise missing and forged samples, altered layouts, tampered bytes,
invalid units, decision thresholds, ties and a fabricated nearest match.

## Independent numerical check

The [verifier](verify.py) does not import the implementation or the
benchmark runner. For every answer it recomputes the chord by the
haversine formula, checks the angle to 2e-12 degrees and the chord to
5e-14 absolute error and independently applies the one-arcsecond cut.
Any closer point must differ in declination by no more than the reported
angular separation. The check expands this band by 1e-10 degrees.

For the ZTF tile a separate [Rust verifier](band.rs) evaluates the
band in bounded storage. Longitudes shifted by 17 degrees are within
±15 degrees, and absolute latitudes are bounded by 35 degrees.
Writing d for angular distance in radians and L for absolute longitude
difference, the haversine identity gives
sin(d/2) ≥ cos(35°) sin(L/2). Since L ≤ 30°, sin(L/2) ≥ 0.98 L/2,
while sin(d/2) ≤ d/2. Therefore L ≤ 1.3 d. The rectangular filter
retains every possible nearer neighbor under these bounds in exact
arithmetic. All bounds are checked on the inputs. The corrected
partition had 2,259,485,867 pairs in declination bands and 13,639,309
left for explicit distance evaluation. No alternative was closer by
more than 1e-13 chord units. For 175 queries another candidate lay
within this margin, including 84 with an exact duplicate of the
selected position. The independent check cannot certify the tie
order. The Astropy comparison checked those indices directly.

## Remaining gaps

There is no general proof for arbitrary Python or floating point state.
Rounding margins for the independent calculations are engineering
tolerances. Warning location, traceback identity, object allocation,
reference counts, arbitrary private caches, callbacks, thread races,
reflection, malformed inputs and custom monkeypatches remain outside
the proof. The Rastropy class has different type and pickle identity.
The new wrapper has a different function identity. A previous build's
[intermittent x87 state mismatch](../development220/REPORT.md#integrated-failure)
did not recur in this suite. This matching change does not resolve its cause.
