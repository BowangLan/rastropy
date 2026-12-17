# Event arrival times and time scale conversions

With the original Astropy imports, place the scope around both event
construction and the first scale access. Astropy stores a read-only copy
of a scale result in the source time's cache. Later reads of the same
scale return that cached object.

```python
import numpy as np
from astropy import units as u
from astropy.time import Time
import rastropy

epoch = Time(51910., 0.00074287037037037, format="mjd", scale="tt")
elapsed = np.linspace(504921600., 504921610., 100_000) * u.s
with rastropy.capture_dispatch() as calls, rastropy.accelerate_time_scales():
    arrival = epoch + elapsed
    utc = arrival.utc
    assert utc is arrival.utc
    assert not utc.writeable
print(utc[[0, -1]].isot)
print(calls)
```

For an import-only change, `from rastropy.time import Time` enables
supported scalar epoch arithmetic and UTC, TAI and TT scale requests directly. The separate scope
also enables numerical preparation in the original Astropy TimeDelta
class and in existing code that imported Astropy before Rastropy.
Use `with rastropy.use_backend("astropy"):` or set
`RASTROPY_DISABLE_ACCELERATION=1` to delegate. Use fresh input objects
when comparing implementations so a cached conversion cannot mask
the work. A scale cache survives scope exit, following Astropy's rules.

## Predict transit windows

The [Kepler example](../examples/kepler_windows.py) uses Astropy
`TimeDelta` multiplication to advance by a whole number of cycles and
division to calculate half a transit duration. It saves both parts of
each Julian date in FITS, so small offsets survive the round trip.
The catalog includes candidate signals and false positives. These
linear predictions ignore timing variations and observing gaps.

Run from the repository root after installing the release build.
The example verifies the public catalog by SHA-256 and refuses to
overwrite output files.

```sh
out=$(mktemp -d)
url=$(uv run --locked --no-sync python -c 'from examples.kepler_windows import URL; print(URL)')
curl -fsSL "$url" -o "$out/dr25.csv"
uv run --locked --no-sync python -m rastropy --scope time-scales --audit \
    examples/kepler_windows.py "$out/dr25.csv" --signals 64 --output "$out/windows.fits"
```

The first 64 signals produce 34,564 windows. Use `--signals 8054`
for the full catalog. The [measurement](benchmarks/development282/README.md)
covers the calculation starting with parsed columns. In the dispatch
audit, look for `time.day_array` with `multiply` and `divide`.

## Repeated exposures

If several detections share a timestamp, keep the original row order.
The same code works when each detection has a different timestamp.

```python
from astropy.time import Time
import rastropy

def label_detections(mjd):
    with rastropy.accelerate_time_scales():
        return Time(mjd, format="mjd", scale="utc").tdb.mjd
```

Alternatively import `Time` from `rastropy.time` and omit the scope.
Both interfaces use Astropy's formats and lazy scale cache. Either
can use the native day splitter for a single unmasked float64 JD or MJD
column. Input, scale and output acceleration are independent.

A conversion crossing TT and TDB can run through an additional path.
The source can be UTC, TAI, TT or TCG and the destination TDB or TCB,
or the reverse. Rust assigns one index per distinct **pair** of
Julian-date words. Astropy computes the complete chain including the
ERFA correction for the first row of each group. Three independent
arrays restore the original shape and order. There is no shared cache
of dates between calls.

This path requires ordinary aligned C-order native float64 components
of equal shape, one to six dimensions, 4,096 through 67,108,864
elements, and at most 65,536 distinct pairs covering at most a
quarter of the input count. Noon numbers must be integers in
[2441320, 2461405]. Fractions must have magnitude at most 0.5 and
must be zero or have magnitude at least 2⁻²⁰⁰. The live calendar
must pass the checks below. A single EarthLocation or the geocenter
is supported. Masks, preexisting or user-supplied TDB corrections,
per-row locations, unsupported date formats and higher cardinality
retain the reference scale conversion. These routes share the version,
thread and floating-point restrictions below.

For an array of UTC times, the dispatch key
`("time.scale", "rust", "utctdb")` indicates grouping. This is
a change of time scale. Calculating a target's barycentric arrival
time also requires a light travel correction and suitable observer
coordinates. See the [NEOWISE and Fermi study](benchmarks/development252/REPORT.md)
and its [MJD follow-up](benchmarks/development253/REPORT.md).

## Modified Julian dates

The public `Time(mjd, format="mjd", scale="utc")` constructor can
normalize a single column in one pass. After Astropy handles array
conversion and masks, the direct path requires default subformats,
unmasked aligned native C-contiguous float64 data, one to six
dimensions, and 4,096 through 67,108,864 values in [1, 2³⁰].
An integral MJD is halfway between two Julian noons. The even noon
wins. Other values use the intervening noon. Outside this range the
ordinary two-step splitter or Astropy handles the entire column.
This interval is about representation. UTC conversions depend on
the live leap-second data and have narrower limits.

For `t.mjd` and `t.to_value("mjd", "float")`, the output kernel
computes `(jd1 - 2400000.5) + jd2` in that order. Both components
must have matching ordinary array layouts as above and every word
must be zero or have magnitude in [2⁻²⁰⁰, 2⁴³). The result uses the
usual format cache. Its key includes the subformat and configured
mask representation. Astropy handles decimal objects, extended floats,
masked components and unsupported formats. A cached read can return
the very same array, so use `.copy()` before editing numerical output.

In `capture_dispatch()` the keys `("time.input", "rust", "mjd")`
and `("time.output", "rust", "mjd")` indicate native preparation and
materialization. Both native input strategies share the input key.
High-cardinality arrays can use these even when scale conversion
stays with Astropy.

## Julian dates in text columns

Keep high-precision decimal dates as strings until `Time` has split
them into two floating-point parts. Converting a whole date to a single
float can discard timing information.

```python
import numpy as np
from astropy.time import Time
import rastropy

dates = np.array(["59000.0000000000000001", "59000.5000000000000000"] * 4096)
with rastropy.accelerate_time_scales():
    times = Time(dates, format="mjd", scale="utc")
    jd = times.to_value("jd", subfmt="str")
    assert jd is times.to_value("jd", subfmt="str")
assert jd[:2].tolist() == ["2459000.5000000000000001", "2459001.0"]
```

The local `rastropy.time.Time` also uses this path. Set `out_subfmt="str"`
or `"bytes"` for text through `.value`, `.jd` and `.mjd`. Each output
is a writable cached array. Audit keys use `time.input` or `time.output`
with `jd.text` or `mjd.text`. Default float output keeps its usual semantics.

On the locked Python 3.12 profile, eligible arrays contain 4,096 to
16,777,216 unmasked elements. Input accepts ASCII digits in byte or
Unicode arrays, with up to 19 places after the decimal point. The
[domain and checks](benchmarks/development305/PROOF.md) cover the
allowed date ranges, inherited decimal settings and fallback behavior.
For file input see the [column example](../examples/julian_dates.py)
and [NANOGrav data preparation](benchmarks/development305/METHOD.md).

## Observer corrections

At a single observing site many sources can share an exposure time.
To calculate time offsets at the solar system barycenter, use
the [Astropy recipe](https://docs.astropy.org/en/stable/time/) with
the actual telescope location, UTC labels and source directions.

```python
from astropy.coordinates import SkyCoord
from astropy.time import Time
import rastropy

def barycentric_times(mjd, ra, dec, site):
    targets = SkyCoord(ra, dec, unit="deg")
    with rastropy.accelerate_time_scales():
        times = Time(mjd, format="mjd", scale="utc", location=site)
        delay = times.light_travel_time(targets)
        return times.tdb + delay
```

The local `rastropy.time.Time` also supports these operations without
a scope. Astropy makes the input time array read-only when attaching
it to the observer frame. The delay is a new TDB TimeDelta. Supplying
the site only as the method argument leaves the Time object's location
unchanged, as in Astropy. For an orbiting platform use its actual
trajectory for a physical correction. A fixed terrestrial location
cannot track its motion.

The Rust path groups exact date pairs under the [repeated exposure
limits](#repeated-exposures). For barycentric and heliocentric light
travel it requires UTC, TT, TAI or TDB, a single ordinary EarthLocation
in metres, the default Astropy astrometry provider, built-in ephemeris
and transforms, and an ordinary scalar or shape-matched ICRS SkyCoord.
Astropy still computes the observer trajectory. Each direction gets
its own projection, including different sources at a common time.
The public scale caches remain full length. Changes to an individual
cached date that split a group prevent reuse of that group plan.

Conversions to and from UT1 with UTC, TAI or TT can also share work
on repeated dates. These and observer corrections need interior
coverage in the current IERS table. Individual corrections, masks,
changing sites and unsupported data follow Astropy for the affected
operation. No sky positions, times or orientation values are stored
across calls by Rastropy. Existing Astropy caches still apply.

`times.sidereal_time("apparent", "greenwich")` can share computations
for all four Astropy apparent sidereal models. For local sidereal
time, omit the longitude if the observer is set. The longitude and
polar-motion parts remain in Astropy. The mean sidereal models do
not use the apparent sidereal kernel. The
[observer study](benchmarks/development254/REPORT.md) describes the
data assumptions, exact comparisons and remaining limits.

## Reading elapsed seconds from FITS

For the [Fermi LAT fixture](benchmarks/development240/REPORT.md),
use the split reference date from the header. Keep the byte order of
the seconds column. An interleaved FITS record usually needs one
contiguous copy. A prepacked array can use the same code.

```python
from astropy.io import fits

with fits.open("events.fits") as hdus:
    events = hdus["EVENTS"]
    h = events.header
    origin = Time(h["MJDREFI"], h["MJDREFF"], format="mjd", scale="tt")
    seconds = np.ascontiguousarray(events.data["TIME"])
    delay = u.Quantity(seconds, u.s, copy=False)
    with rastropy.capture_dispatch() as trace, rastropy.accelerate_time_scales():
        times = origin + delay
print(trace["time.offset", "rust", "add"])
```

This example uses this file's time scale, units and zero point. Other
instruments may specify these differently. Always check the header.

## When Rust runs

* The tested build uses x86-64 Linux, CPython 3.12, Astropy 7.2.4,
  PyERFA 2.0.1.5, ERFA 2.0.1, NumPy 2.5.5, nearest rounding,
  gradual underflow, masked floating-point exceptions and NumPy's
  default error settings. Unrecognized environments stay with Astropy.
* Scale conversion accepts ordinary aligned, native-endian, contiguous
  float64 Julian day arrays in C order. Both components have the same
  shape, one to six dimensions and 4,096 through 67,108,864 elements.
  The first part is an integer in [2441319, 2500000]. The absolute
  second part is at most half a day. The UTC route checks up to
  32,768 consecutive day numbers plus neighboring midnights with live
  ERFA calls. Every probe must have status zero and agree with a
  drift-free integer offset table. This excludes dubious UTC years and
  the pre-1972 drift era. A table change takes effect on the next
  uncached conversion.
* The reviewed formats are jd, mjd, unix, unix_tai, gps, iso, isot,
  yday, datetime, datetime64, cxcsec and fits. The converter retains
  the original scale cache, time format, output subformats, precision
  and location handling. Masks, invalid dates, unknown formats, other
  scales and unsupported layouts continue through Astropy. An
  unsupported scale conversion may still use the separate numerical
  split for eligible intermediate arrays inside the scope.
* The original large-array split accepts the same array layouts and sizes, with a
  matching second array, a zero-dimensional float64 array or a Python
  float. It admits no multiplication factor and either no divisor or
  a Python float divisor of 1 or 86,400. Each nonzero component must
  have magnitude from 2⁻²⁰⁰ inclusive to 2⁴³ exclusive.
  A nonnative first array with a Python float as the second argument
  can also use this split after byte swapping.
* The [additional arithmetic paths](benchmarks/development282/PROOF.md)
  accept Python floats, NumPy float64 scalars and aligned, native,
  C-contiguous float64 arrays without dtype metadata. They support
  broadcasting up to six axes with 1 to 67,108,864 result elements.
  The two components have the same magnitude limits as above. A single
  multiplier or divisor can have magnitude in [2⁻⁴⁰, 2⁴⁰). Only
  multipliers can also be zero. The scaled high word must have
  magnitude below 2⁴⁴. If any element fails a guard, the whole
  operation returns to Astropy.
* For `epoch + durations` and `epoch - durations`, the epoch can be
  an unmasked, location-free scalar or array in UTC, TAI, TT, TCG, TDB,
  TCB or UT1. Durations are ordinary float64 quantities in `u.s`, `u.ms`,
  `u.min`, `u.h` or `u.d` in either byte order. Native float64 Julian parts
  and durations must use aligned, contiguous C storage without dtype
  metadata. The continuous-scale first part has magnitude below 2³¹
  days and the second at most 0.5 day. The 2⁻²⁰⁰ through 2⁴³ magnitude
  test above applies to nonzero durations. Either operand may be a scalar.
  Otherwise use matching shapes or an (N, 1) column of epochs with a (K,)
  duration array. The result can have zero to six dimensions and one to
  67,108,864 elements. Unrecognized shapes use Astropy broadcasting.
  UTC shifts convert to TAI, apply the duration and return to UTC.
  Both conversions check live ERFA data. See [UTC exposure arithmetic](time-offsets.md)
  for the exact boundaries, dispatch labels and checks.
  In `rastropy.time.Time`, the local ISO, ISOT, YDAY and datetime64
  [format classes](benchmarks/development240/PROOF.md#format-identity)
  delegate these operators. The original `astropy.time.Time` inside the
  scope can accelerate all twelve reviewed formats.

## State and limits

The scope temporarily wraps `Time._set_scale`, `Time.__add__`,
`Time.__sub__` and `day_frac`
in `astropy.time.core`, `formats` and `utils`. Other threads can see
the bindings. Only the active main-thread context uses the accelerated
routes. Saved aliases can continue to use original code. Nested scopes
restore the outer state. External replacements are left in place at
exit. Use synchronous execution with unmodified methods and fixed
inputs, floating-point controls, time registries and leap table during
a call. No leap table is stored in Rastropy.

See the [Fermi data study](benchmarks/development235/REPORT.md),
[proof assumptions](benchmarks/development235/PROOF.md) and
[calendar formatter](time.md).
