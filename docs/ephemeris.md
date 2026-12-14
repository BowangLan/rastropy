# Experimental ephemeris reuse

`rastropy.reuse_ephemerides()` is an explicit context for code that repeatedly
transforms coordinates on equal time grids. It works with the original Astropy
classes and callers such as Astroplan. Original ERFA computes a cache miss;
hits copy its exact stored position/velocity bytes into fresh owned outputs.

```python
import numpy as np
from astropy import units as u
from astropy.coordinates import get_sun
from astropy.time import Time
from rastropy import reuse_ephemerides

times = Time("2026-06-01", scale="utc") + np.arange(4320) * u.minute
with reuse_ephemerides() as reuse:
    first = get_sun(times)
    second = get_sun(times.copy())
```

Construction installs nothing. An admitted entry temporarily owns `erfa.epv00`;
exit restores that binding and clears retained payloads, including body errors.
Installation requires the main thread and rejects nested or reused active
owners. Entry is passive when the backend/environment disables acceleration or
the version/native runtime context is unsupported. Enabling acceleration after
passive entry requires a new scope. Dynamic tracing, error-policy, rounding or
binding-guard failures delegate each call to original ERFA even when a wrapper
is installed. A live owner also observes backend and disable-setting changes.

Exceptions caught during entry setup roll back its owner, ContextVar and any
binding still owned by that setup before re-raising the original exception.
Python's external return-event trace callbacks and arbitrary asynchronous
interruption of entry, exit or rollback are outside this guarantee. Body errors
still trigger ordinary context cleanup.

The current native domain uses Linux CPython 3.12, Astropy 7.2.4, NumPy 2.5.5
and PyERFA 2.0.1.5 with ordinary unmonitored runtime/error/rounding policies.
Inputs are equal-shaped, plain aligned native-float64 C arrays, one-dimensional,
with lengths 3, 100 or 256–131072. Integral JD1 lies in [2415021, 2488069]; JD2
is signed zero or finite normal with absolute value at most 0.5. Other inputs
call original ERFA. Pre-bound aliases of `epv00` bypass the scope.

The default budget is 64 MiB and 16 entries. `max_bytes` accepts 32768 through
128 MiB and `max_entries` accepts 1 through 32. These bound accounted retained
cache buffers, rather than total process memory or transient allocations.
`reuse.snapshot()` reports observed hits, misses, fallbacks and lifecycle state.
Snapshot counters describe this scope's work; they are not workflow coverage.

The [source argument](prototypes/epv00-modern110/PROOF.md) proves a conditional
status-zero bound with a rounding margin. Full ordered input-word equality,
including signed zero, prevents cache hash collisions from substituting inputs.
The source and tests distinguish that reasoning from finite empirical checks.
Arbitrary concurrent mutation, reflective callable identity, unknown local
monitoring registrations, sticky FENV/traps, errno, allocator/traceback identity
and complete hidden state remain outside the proof.

Private-build evidence remains bound to its original sources and binaries:
[modern-date checks](prototypes/epv00-modern110/README.md) and
[complete Astroplan diagnostic](benchmarks/astroplan-small108/REPORT.md).
Those passes and timings do not establish an integrated-build speedup.
The original whole-recipe references themselves have unequal raw state/plots.
There is no general 100×, whole-project or population-coverage claim for this API.
