# UTC arithmetic for exposure windows

Use a column of dates and a row of durations to construct start, midpoint
and end times. The public [Astropy time model](https://docs.astropy.org/en/stable/time/)
uses two Julian-date components. A [TimeDelta](https://docs.astropy.org/en/stable/api/astropy.time.TimeDelta.html)
cannot have UTC as its scale because days in UTC need not all have the
same duration.

```python
import numpy as np
from astropy import units as u
from astropy.time import Time
from rastropy import accelerate_time_scales, capture_dispatch

mid = Time(["2016-12-31T23:59:60", "2017-01-01T00:01:00"], scale="utc")
offsets = np.array([-1.0, 0.0, 1.0]) * u.s
with capture_dispatch() as audit, accelerate_time_scales():
    windows = mid[:, None] + offsets

print(windows[0].isot)
# ['2016-12-31T23:59:59.000' '2016-12-31T23:59:60.000' '2017-01-01T00:00:00.000']
print(audit["time.utc_offset", "rust", "add"])
```

For existing scripts, use `uv run python -m rastropy --scope time-scales --audit plan.py`.
The local `rastropy.time.Time` class also uses these routes on eligible
formats. Check the [runtime, unit and layout requirements](time-scales.md#when-rust-runs).
The audit distinguishes `time.utc_offset`, `time.grid_offset` for new
continuous-scale shapes, and `time.offset` for the prior large array
path. Subtraction uses the reason `subtract`. A zero count can mean
delegation. Other components of the calculation can still reach Rust.

## Conditional equivalence

The [route](../src/rastropy/time/_scales.py) is limited to exact
classes and checked bindings in a single synchronous context. It assumes
standard unit conversions, time scales, format constructors and ERFA
functions, no intervening changes to the leap table, no input mutation
during the operation, enough memory, ordinary IEEE binary64 evaluation
and a supported floating-point environment. The reference is Astropy
7.2.4 with the locked NumPy and ERFA versions.

1. On UTC input, convert both parts to TAI. Do the reverse conversion
   only after completing the shift. For fewer than 4,096 elements each
   hop calls the original ERFA ufunc and requires zero status everywhere.
   Both source and destination hops require their input Julian days in
   [2441319, 2500000] and second components in [−0.5, 0.5]. Larger
   endpoints use the [existing time-scale kernel](../rust/src/time_scale.rs)
   with a fresh midnight table. The sizes at the two endpoints need
   not match. A rejected hop leaves the original operands alone so the
   reference can handle a warning or failure. No TAI value is obtained
   through the input object's cached `.tai` attribute.
2. For each duration, convert seconds, minutes, hours or milliseconds
   by dividing by the number of those units per day. Days skip division.
   The first split uses the compensated quotient when necessary. The
   second uses divisor one, reproducing the normalization in TimeDeltaJD.
   Add or subtract corresponding components, then split again. These are
   separate binary64 expressions with the same order as the scalar
   [Rust offset calculation](../rust/src/time_scale.rs). A single
   duration reuses only its first two splits. A grid computes the two
   splits once for each duration. They occupy the first output row
   while the remaining rows are written. Transforming that first
   row last reads each pair before overwriting it. A single epoch
   reuses only its own normalized components.
3. Matching C-order arrays use the same index. A scalar always uses
   index zero. In an N by K grid the source indices for output `i*K+j`
   are `i` and `j`, for `0 <= i < N` and `0 <= j < K`. Integer division and
   remainder by K are the inverse. Thus every output occurs exactly
   once and each pair matches NumPy broadcasting. The product is checked
   for overflow and bounded before allocation. If either dimension is
   one, reuse of the corresponding single value gives the same formula.
4. Allocate independent outputs. As in the reference, use the original
   replica to carry format and info state. Remove stale UT1 and TDB
   corrections. On a round trip through TAI, construct the final UTC
   format from the two normalized results. Other scales use the existing
   setters. Input validation and numerical checks precede replication.

This is a reduction to the existing split and scale primitives, conditional
on their numerical equivalence. It does not establish a universal rounding
proof for those primitives. The [differential tests](../tests/test_time_scales.py)
check types, shape, strides, flags, component bytes, memory independence,
cache observations, metadata, mutation, warning text and failures. They
exercise exact leap seconds, float neighbors and dates across the modern
leap table. The [buffer tests](../tests/test_native_buffers.py) check
alignment. These checks are empirical. They cannot prove parity for all
inputs, all hidden state, tracing, custom descriptors, allocation failures,
warning stack depth, floating-point flags or externally modified registries.
Unsupported combinations, including masked dates and quantities with
unrecognized units, retain the Astropy operator.

## Interval boundaries

[Exact edge cases in synthetic photon data](benchmarks/development277/BOUNDARIES.md)
show why the order of operations matters. Computing an endpoint by
shifting a UTC date and computing it from elapsed seconds can give
slightly different two-part dates. On the pinned stack, even a difference
under five picoseconds can change an inclusive comparison. Both Astropy
and the Rust scope reproduced that decision.
