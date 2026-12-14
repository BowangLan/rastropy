# Geometry parity record

## What is established

The [public contract](../../solar-geometry.md) describes the supported
arrays and opt-in API. The comparison is with Astropy 7.2.4, NumPy
2.5.5 and pyerfa 2.0.1.5 under CPython 3.12, GNU/Linux x86-64. See
[Astropy's representation guide](https://docs.astropy.org/en/stable/coordinates/representations.html)
for terminology. The captured environment and installed source determine
the reference behavior. The current online guide can describe other releases.

### Reasoning over the entire admitted domain

These are conditional source arguments, under the assumptions below.

1. For a valid input of length n, each one-dimensional vector starts
   at its data address and ends before address + (n − 1) × stride + 8.
   The only accepted strides are 8 and 24. The maximum span is at most
   24 × 2^26 bytes, which fits the supported address arithmetic. Packed
   output spans 24n bytes. Conservative interval intersection checks
   reject overlaps between written storage and any other argument
   except mutually read-only inputs. Length and dtype checks precede
   borrowing and iteration. On each successful iteration the next index
   is written once. After k rows the prefix of length k equals the
   scalar algorithm evaluated on the corresponding original rows.
   Induction proves correspondence to that scalar algorithm.
2. Python allocates scratch arrays and never publishes them on a
   numerical decline. Input arguments are only read by conversion and
   rotation kernels. A late rejection may change private scratch contents
   but does not expose partial output through the public method. Wrapping
   is in place and runs its domain scan before mutation. The
   [earlier wrapping argument](../development228/PROOF.md) still applies.
3. Every integer in [−2^53, 2^53] has an exact binary64 representation.
   The Python integer range check precedes casting. With absolute finite
   bounds of 2^400 on coordinates and matrix entries, the sum of three
   squares and the sum of absolute products are bounded by 3 × 2^800,
   well below binary64 overflow. This does not preclude underflow.
4. The scope's finally block resets its context token and restores
   each class attribute still owned by this installation, including the
   original classmethod descriptors. Saved pre-scope bound methods
   retain their original function. A saved method can still invoke
   another scoped operation. The captured aliases themselves do not
   become Rust functions.

These arguments establish bounds, traversal and ownership properties
for valid storage and ordinary control flow. They do not prove every
Python observable or library floating-point result.

### Numerical obligations

The forward calculation preserves the ordering of
[ERFA s2c](https://raw.githubusercontent.com/liberfa/erfa/v2.0.1/src/s2c.c)
and [s2p](https://raw.githubusercontent.com/liberfa/erfa/v2.0.1/src/s2p.c).
It scales to radians, computes the unit vector and then multiplies by
radius. The inverse uses the rounded planar square x² + y².
Longitude is positive zero when that value is zero, including underflow,
and otherwise atan2(y, x). Latitude is positive zero when z equals zero,
including negative zero, and otherwise atan2(z, sqrt(x² + y²)). Distance
uses sqrt((x² + y²) + z²). Compare [c2s](https://raw.githubusercontent.com/liberfa/erfa/v2.0.1/src/c2s.c),
[p2s](https://raw.githubusercontent.com/liberfa/erfa/v2.0.1/src/p2s.c)
and [pm](https://raw.githubusercontent.com/liberfa/erfa/v2.0.1/src/pm.c).
Astropy still constructs the output objects, normalizes Longitude and
enforces class and unit constraints. The adapter explicitly removes the
Longitude subclass for angular radius output, reproducing Astropy's
post-ufunc Angle handling.

Assume valid, stable NumPy storage, no concurrent mutation, sufficient
memory, round-to-nearest, gradual underflow and no unobserved changes
to the pinned dispatch or unit registries. The GIL remains held. A
hardware rounding-mode change is not screened. The guards cover specific
bindings and default NumPy error settings. They cannot detect arbitrary
monkeypatching, unsafe views, changes inside functions, or all effects
of hooks, reflection and concurrent or asynchronous code.

Floating-point equivalence still depends on the compiler, arithmetic
ordering, the platform math library, zero signs, subnormal handling
and propagation of NaN payloads. Rust sin_cos and atan2 have no
cross-platform bitwise identity established here. The grid verifies
all tuples on the chosen finite axes for this binary. It cannot prove
identity on all binary64 values. Mixed NaN encodings, signaling NaNs,
infinities and excessive magnitudes delegate. Flag bits, errno,
allocation order, warning source locations, traceback identity, object
lifetimes and arbitrary callback ordering are outside the geometry claim.

## Empirical checks

| Check | Evidence and boundary |
| --- | --- |
| [New differential suite](../../../tests/test_geometry_conversion.py) | 481 cases. Exact class, bytes, bases, shapes, flags, strides, sharing, units, key order, selected metadata, warnings, dispatch, immutable inputs and exceptions. Includes eight mixtures of Distance components, all eight integer widths/sign combinations, threshold neighbors, poles, NaNs, signed zeros, odd lengths, read-only views, masking, metadata and helper changes, context and thread behavior, and SkyCoord through Galactic and back. |
| [Grid and stress](check_grid.py) | Four raw numerical paths. All 29³ rows per grid and eight seeded sets of 131,072 rows per path. [11,802,615 output fields](raw/grid01.json) matched the ERFA ufuncs bitwise. |
| [Current wheel](raw/complete.log) | 162 [Rust tests](raw/rust.log) passed. Python reported 14,284 passes, 389 passing subtests and two failures. The [isolated run](raw/isolated.log) passed all 1,071 checks. The [MAD qualification](raw/qualify.xml) ran 960 cases on the staged binary before its digest was added to the supported builds. |
| [Astropy suites](../development228/upstream.py) | 446 tests passed in each role. Traces show reference fallback for these small or unsupported cases. Large native behavior requires the separate checks. |
| [Live comparison](shadow.py) | On the original trajectory, attempt Rust without passing its result downstream. Compare output signatures and data hashes, component relationships and units, no input change and no output sharing. 137 accepted and four declined among 141 calls of at least 1,000 elements. All four declines had mixed NaN signs. |
| [Example driver](gallery.py) | The original, identical control and candidate agree at all 28 statement checkpoints on recorded names, warning counts and available map hashes. Selected solar contexts, transform graph and method bindings restored. Final map state, times, WCS, metadata, seven warnings, RGBA buffers and selected plotting state agree. The [fresh run](raw/replay.jsonl) independently repeated preflight. No full object graph, process-state, GUI event or network equivalence proof. |
| [Audit checks](test_verify.py) | 26 checks including altered data, role order, digests, timing, controls and interval rules. The audit also recomputes the ERFA reference from the captured arrays. Hash comparisons assume SHA-256 collision resistance. |

Intermediate harness errors remain documented. An early test saved
methods before entering the scope, so it missed dispatch. The final
suite tests that alias behavior separately. A pilot reconstruction of
solar coordinates used the wrong longitude wrap boundary. Its
[input check failed](raw/smoke01.log) before measurement. The corrected
version uses 180° and requires all full-length inputs to match their
captured bytes. The initial extra consumer tests used Quantity.tobytes
and omitted IORegistryError. The [corrected cases](test_consumers.py)
read NumPy data and compare the actual exception type and message.

## Open floating-point environment failures

The unchanged [time-series state test](../../../tests/test_guard_ambient.py)
failed for legacy and default admission in the full run at byte 22,
the first x87 instruction history byte in the serialized state. This
also occurred in [prior testing](../development228/REPORT.md). We kept
the exact equality check and both failed outcomes.

[Python controls](ambient.py) alternated 1,536 trials per mode with a
nonzero seeded environment. Six guarded calls, three empty paths and
132 Python loops showed differences, all confined to bytes 22–33.
One empty trial failed during setup. Explicit restoration after a loop
showed zero differences. Only one of the six guarded mismatches
coincided with a switch visible to getrusage. This does not assign a
cause to any individual failure.

The separate [GNU x86-64 C control](sleep_control.c) uses neither
Python nor the extension. It seeds a real x87 history pointer. Of
1,024 trials per arm, the state changed in 840 sleep trials, zero
immediate observations, one immediate restore trial and zero trials with
sleep followed by restore. Changed fields were confined to the x87
history region. Host activity can affect these bytes. This experiment
does not rule out a product defect or prove restoration between calls.
The [raw records](raw/control.csv) and [audit](AUDIT.json) remain
available. No stricter workflow or release qualification follows from
the focused pass.
