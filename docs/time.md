# Time compatibility and calendar output

`rastropy.time.Time` subclasses Astropy's Time. The reference library
manages locations, masks and caches. The [time scale path](time-scales.md)
covers eligible two-part dates and UTC, TAI and TT conversions.
`TimeDelta` and other public exports remain reference objects.
The local class views the live registry and supplies format subclasses
for specific operations. Shallow and deep copies of the view are independent
snapshots. Restoring them through the view preserves Astropy's own classes.

## Parsing and formatting numeric timestamps

```python
import numpy as np
from astropy.time import Time
from rastropy import accelerate_time_strings, capture_dispatch

times = Time(60200 + np.arange(4096) / 86400, format="mjd", scale="utc", precision=6)
pattern = "%Y-%m-%dT%H:%M:%S.%fZ"
with capture_dispatch() as routes, accelerate_time_strings():
    text = times.strftime(pattern)
    parsed = Time.strptime(text, pattern, scale="utc", precision=6)
    display = parsed.iso
print(display[:2], routes)
```

The scope keeps existing Astropy `Time` aliases. For direct imports,
`from rastropy.time import Time` also accelerates these methods. Both
forms delegate unsupported strings to Astropy. The native paths handle
fixed-width numeric calendar fields, including ordinal dates, and ISO
timestamps with fractional seconds and a trailing UTC `Z`. The literal
`Z` in a custom format does no scale conversion. Convert to UTC first.
Keep both Julian date arrays if microsecond rounding would lose information.
See the [supported domain and parity checks](benchmarks/development260/PROOF.md).

## Python datetime and timedelta batches

```python
from datetime import timezone
import numpy as np
from astropy.time import Time, TimeDelta
from rastropy import accelerate_datetime, capture_dispatch

visits = Time(60000.0 + np.arange(4096) / 86400, format="mjd", scale="utc")
intervals = TimeDelta(np.diff(visits.mjd), format="jd")
with capture_dispatch() as routes, accelerate_datetime():
    timestamps = visits.to_datetime(timezone=timezone.utc)
    durations = intervals.to_datetime()
    recovered = Time(timestamps)
    elapsed = TimeDelta(durations)
print(timestamps[:2], durations[:2], routes)
```

This synchronous main-thread scope covers the original classes, including
previously imported aliases. It temporarily replaces two format classes'
conversion methods and properties. The local `rastropy.time.Time` also
uses the calendar conversion without a scope. The scope is required for
`TimeDelta` acceleration. Constructing Python objects rounds to microseconds
as in Astropy. Keep the two Julian date parts for higher precision.

The guarded route requires CPython 3.12, Astropy 7.2.4, NumPy 2.5.5,
PyERFA 2.0.1.5 and the standard floating-point environment. Batches have
256 to 8,000,000 elements, one to six dimensions and contiguous aligned
format buffers. Only exact Python datetimes with no timezone or the
UTC singleton and exact timedeltas use native input conversion. UTC
output accepts standard fixed offsets and `ZoneInfo`. Leap seconds,
dubious dates, custom timezones and duration overflow defer to Astropy.
See the [parity argument and limits](benchmarks/development257/PROOF.md).

## Reading datetime64 arrays

```python
import numpy as np
from rastropy.time import Time

exposures = np.datetime64("2016-12-31T23:59:59.999999800") + np.arange(512)
t = Time(exposures)
assert t.scale == "utc" and t.format == "datetime64"
assert t.isot[200] == "2017-01-01T00:00:00.000"
```

The accelerated path constructs independent, writable, two-part Julian dates
from NumPy's integer counts. The guarded implementation supports Astropy
7.2.4, NumPy 2.5.5 and PyERFA 2.0.1.5 with the default NumPy error policy.
It accepts ordinary aligned, native-endian, C-contiguous datetime arrays of
at least 256 timestamps, with a unit step in days, minutes, seconds,
milliseconds, microseconds or nanoseconds. Inputs must have four-digit
calendar years 0001–9999, no NaT or dtype metadata and default input
subformat. Both inferred and explicit `format="datetime64"` are supported.

For UTC, the inclusive span must fit in 32,768 days starting in 1972 or
later. ERFA must recognize every day without warnings and report an
ordinary or positive-leap day. A live check avoids a stale leap table.
NumPy cannot spell a leap second. Its timestamps just before and after
the transition still need the appropriate astronomical day lengths.
Unsupported cases use Astropy, including NaT masking, unsupported
resolutions, dubious UTC years and nonstandard parsers.

For libraries that already imported the original class, use the main-thread
scope. The original `Time` class and previously imported aliases continue
to work.

```python
import rastropy
from astropy.time import Time as OriginalTime

with rastropy.accelerate_datetime64(format_strings=True):
    original = OriginalTime(exposures)
    stamps = original.isot
assert type(original) is OriginalTime
assert np.array_equal(original.jd1, t.jd1)
assert np.array_equal(original.jd2, t.jd2)
```

This opt-in context temporarily wraps `TimeDatetime64.set_jds`.
Setting `format_strings=True` also wraps `TimeString.value` for ordinary
ISO, ISOT and YDAY output. The original descriptors are restored on
exit, including exceptional exit, unless another caller replaced them.
Other threads delegate. Entering on a worker thread raises RuntimeError.
Avoid concurrent registry edits and shared-buffer mutation.
The local ISO, ISOT and YDAY parsers preserve Astropy's C-parser selection
and its `use_fast_parser` configuration.

See [the parity contract](benchmarks/development222/PROOF.md),
[the GOES-15 example](../examples/goes_flare.py) and
[the benchmark report](benchmarks/development222/REPORT.md). The
[time-series state failure](benchmarks/development222/REPORT.md#results-and-unresolved-state-failure)
remains unresolved.

## Existing native formatting domain

ISO, ISOT, YDAY and datetime64 output can accelerate when there are at least
256 finite ordinary ndarray JD values, standard supported subformats and no
custom string-generation methods/templates. ERFA `d2dtf` still performs the
calendar conversion, leap handling and rounding. Rust never approximates JD to
calendar fields or reimplements a time-scale transformation.

String formats retain the existing native UTF-32 assembly. Variable-width years,
precision 0–9 and date/date_hm/date_hms forms are supported. YDAY retains the
reference's Python-datetime year limitation and specified failure. Scalars,
small/empty calls, masked JD arrays, custom formats and unsupported state use
Astropy. These are dispatch restrictions, not restrictions of the reference API.

## Direct datetime64 counts

Ordinary datetime64 formatting now bypasses both the Unicode intermediate and
NumPy's subsequent string parser. It uses the same ERFA calendar fields and
exact integer arithmetic:

1. As in Astropy's `TimeDatetime64`, temporarily set precision to 9 for the single
   ERFA call, regardless of the caller's requested precision.
2. Convert the provided integer year/month/day to proleptic Gregorian days since
   1970-01-01 using a 400-year-era calculation. Euclidean division handles
   astronomical year 0 and negative years without truncation errors.
3. For `date`, return day counts with dtype `datetime64[D]`. For `date_hm`, append
   integer hours/minutes and return `datetime64[m]`. For `date_hms`, append clock
   seconds and the nine-digit ERFA fraction and return `datetime64[ns]`.
4. Restore the original precision before returning the dtype view.

This reproduces the units inferred by the original Unicode→NumPy conversion.
The supplied calendar fields are validated. Intermediate calculations use i128;
all valid i32 calendar years and fields fit within that arithmetic. Day/minute
counts remain within i64 over that range. Nanosecond counts deliberately retain
the low 64 bits, matching the current reference NumPy conversion's wrap behavior
outside its nanosecond date range. The exact i64 minimum bit pattern becomes NaT
when viewed as datetime64, including when a valid calendar date maps to that
sentinel. This behavior is tested at the 1677/2262 boundaries and against an
independent NumPy parser over a seeded broad calendar grid. It must be
revalidated if the supported NumPy implementation changes overflow semantics.

There is no floating-point epoch multiplication, approximate JD conversion or
roundtrip through Python datetime in this direct path. The result owns eight
bytes per element. For modern four-digit years, the previous nanosecond path
also materialized 29 UTF-32 characters, or 116 bytes per element, before parsing
an additional i64 result. ERFA fields, normalization and Rust input snapshots
still consume memory and are included in benchmarks; this is not a claim that
the entire Time object or operation occupies only eight bytes per value.

## Leap seconds and failure-state parity

NumPy's datetime64 parser rejects a seconds field of 60/61. For a `date_hms` batch
containing such fields, the direct integer function declines the result and the
existing Unicode path uses the fields already returned by ERFA. Precision is
restored before the final NumPy cast, so the original exception category,
message and state are preserved. ERFA is not called a second time and its
warnings are not duplicated. Date/minute subformats omit seconds and therefore
remain valid even for an instant within a leap second, matching the reference.

Errors before the reference's precision-restoration point keep its corresponding
state behavior. Masked NaT inputs continue through Astropy's masked machinery.
The direct output sentinel can also be NaT without an input mask; it is not
silently replaced with a convenient neighboring timestamp.

## Ownership, serialization and state

Calendar arrays are normalized to aligned contiguous int32. Rust verifies their
layout and copies them into owned buffers before releasing the GIL. Output
transfers an owned int64 allocation into NumPy and is viewed with the selected
unit/shape; caller JD and field buffers are not mutated. The string path and
its output representation remain unchanged for non-datetime64 formats.

Inherited cache invalidation, slicing, readonly views, assignment, scale
conversion and precision/subformat state are differentially tested. Pickle
preserves the local class. ECSV and YAML deliberately write canonical Astropy
Time tags so unmodified Astropy can read them; these formats restore reference
Time objects. The original class identity and format registry remain untouched.
Exact local class identity and pickle bytes necessarily differ from Astropy's.
Cross-module tests combine Time with local Tables, SkyCoord and high-level WCS,
checking metadata, masks, two-part JD, serialization and native/fallback routing.

## Evidence and proof obligations

The Gregorian-era formula and integer unit conversion admit exact-arithmetic
reasoning, with explicit bounded intermediates. That reasoning is not a
machine-checked proof of the Rust code, binding, ERFA or NumPy. Tests compare
output integer bit patterns and dtype units exactly against Astropy, not using
floating-point tolerances or treating all NaT outputs as interchangeable.

`tests/test_time.py` covers precision, shapes, scales, rounding/day rollovers,
leap seconds, variable years, subformat units, ns wrap/NaT boundaries, seeded
calendar fields against the independent NumPy parser, input immutability,
private layout checks, custom registry replacement, caches, output errors,
serialization and backend control. Native dispatch is asserted explicitly.
Different ERFA/NumPy releases, endian architectures, arbitrary custom internals
and every representable JD input are not exhaustively proved equivalent.
Concurrent mutation while validation/snapshotting executes is outside the domain.

Standalone profiling motivates removing string work, but published speed and
memory claims require the paired workflow harness on a frozen implementation.
The formatter still depends on ERFA calendar conversion. The separate
[Fermi study](benchmarks/development235/REPORT.md) measures UTC, TAI
and TT conversion and event preparation.

The post-0.12.1 working-tree correction copies accepted native datetime64 values
after their final reshape, matching the reference's NumPy-owned C-order result.
Unicode results now expose the same flat, owning NumPy Unicode base as
the corresponding reference reshape. The
[storage regressions](../tests/test_time_storage_ownership.py) compare ownership,
real resize behavior, cache mutation/invalidation, layouts, dtype, boundary
admission and fallback failures. Earlier timing evidence retains its original
source and predates this additional copy.
