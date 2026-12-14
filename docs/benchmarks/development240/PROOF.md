# Arrival times · evidence and limits

## Contract under review

For an admitted scalar `Time` and an ordinary array `Quantity`, evaluate
`t + q` or `t - q`. Preserve the two separate binary64 Julian days, including
zero signs, data layout, replica type, formatting and precision. Clear
obsolete time corrections on the result. Preserve the source epoch, its
cached values, input bytes and result independence. Follow Astropy for
unsupported inputs and failures. The public surface includes the
[local Time class](../../../src/rastropy/time/__init__.py) and original
Astropy Time inside [the scope](../../../src/rastropy/time/_scales.py).

[The supported domain](../../time-scales.md) requires a well-formed epoch
from ordinary Astropy construction, fixed unit and format registries, no
per-instance method overrides and synchronous execution in the owner
context on the main thread. In particular, the two scalar date parts are
normalized and the first is integral. The kernel checks size and magnitude
but does not establish provenance of objects with manually edited internals.
Inputs and bindings must remain stable during each call. Assume correct
NumPy array descriptors, valid backing allocations, enough memory,
standard masked floating-point traps, round to nearest even, gradual
underflow, and the pinned runtime. See [exact identities](raw/reference.jsonl)
and [build sources](source.json).

## Arithmetic argument

[Astropy's time documentation](https://docs.astropy.org/en/stable/time/index.html)
describes the two-component representation. The oracle for behavior is the
installed Astropy 7.2.4 source. Inspect `time/utils.py`, `time/formats.py`
and `time/core.py` in the locked environment. Let `S(a,b,D)` denote
`day_frac(a,b,divisor=D)`, with `D=0` here denoting no divisor.
For an element `x`, use this order of operations.

1. `(j,f) = S(x,+0,D)` as in `quantity_day_frac`. Days use 0. Hours,
   minutes, seconds and milliseconds use 24, 1,440, 86,400 and 86,400,000.
   Using a pre-rounded reciprocal would change some results.
2. `(j,f) = S(j,f,1)` as in `TimeDeltaJD` normalization. Even an
   exact divisor of one does not justify dropping the full normalization.
3. `(jd1,jd2) = S(t.jd1 ± j,t.jd2 ± f,0)` with the same operator on each
   part. The duration has no declared scale. Each accepted epoch scale
   supports this duration directly. UTC follows the original operator
   because the reference can switch to TAI and back.

[The Rust implementation](../../../rust/src/time_scale.rs) evaluates these
stages per element after checking the entire input. It keeps separate
rounded sums and compensation terms. For a quotient `q` and divisor `d`,
write `h` for the high part of `q`, `l = q - h` and `p = q*d`. The
reference product residual reduces, in operation order, to
`l*(+0) - (((p - h*d) - l*d) - h*(+0))` because the high and low
parts of `d` are `d` and `+0`. The products with zero are retained to
preserve signed-zero behavior. The split uses the same corrected quotient,
nearest integral day and half-day carry. No FMA contraction or reassociation
is assumed. The scalar loop has no inter-element dependency. If the scalar
equations agree and the layouts are valid, elementwise agreement extends
to every index by the correspondence between C-order flat indices and
the original multidimensional shape.

Python uses the ordinary replica, drops the two delta attributes, sets
both result arrays and calls the original scale mechanism. The supported
scale is unchanged. Unsupported arithmetic falls back to the original
operator. Individual numerical splits or conversions may still run in
Rust inside that operator. Empty batches, unsupported units, subclass
behavior and error reporting depend on the reference environment.

## Proven local facts

[The Z3 model](proof.py) checks that each set of preconditions is satisfiable
before asking for a counterexample. [All 20 queries](raw/proof.json)
returned `unsat` on Z3 4.15.4.

| Queries | Statement in the model |
|---:|---|
| 1 | For binary64 magnitudes below 2⁴⁴, adding then subtracting 2⁵² under nearest-even is numerically equal to rounding to an integer. IEEE equality ignores the sign of zero. Rust separately copies the sign. |
| 8 | Reversing eight bytes sends each input byte to its opposite position. |
| 2 | The bit guard accepts either zero or exponent fields 823 through 1065, excluding infinities and all NaNs. |
| 1 | Flat element byte ranges are in bounds for lengths 1 through 2²⁶, including the last byte. |
| 5 | Each accepted positive divisor has a split residual with the IEEE bits of positive zero. |
| 1 | For finite real fractions and tails, testing a half-day with an outward tail selects the same correction branch as multiplying by the sign of the tail. |
| 2 | Given the integer day bounds, the sum and difference have magnitude below 2⁴⁴ and hence are exactly representable in binary64. |

These are implications in small models. The translation from Astropy and
Rust to the equations, bounds for all intermediate floats, exact compiler
instruction behavior, allocation ownership and Python state transitions
remain proof obligations. No machine-checked equivalence claim covers the
whole operator. This comparison concerns agreement with pinned Astropy.
It does not prove a correctly rounded real-valued physical instant.

## Empirical validation

* [Differential tests](../../../tests/test_time_scales.py) cover both
  classes, operators, units, supported scales, both byte orders, half-day
  neighbors and result edits. They compare warnings and errors, metadata,
  cache and source state, read-only buffers, aliases and dispatch counts.
  Cases include a 4,095/4,096 boundary, degree-six and degree-seven shapes,
  reversed and misaligned storage, nonfinite and out-of-range values,
  incompatible units, masks, locations, alternate error modes, binding
  replacement and a UTC leap second. The first observation helper called
  unsupported `Quantity.tobytes` on both sides. The [failed attempt](raw/quantity-serialization.log)
  is retained. Comparing the underlying ndarray and requiring success
  prevents that symmetric error from passing as parity.
* [The installed-wheel sweep](sweep.py) uses 16 significands in every
  accepted normal exponent bin, signed copies, zeros, unit multiples
  and half-day neighbors. It compares both component words for 7,974
  elements at six epochs, five units, two byte orders and two operators.
  [All 956,880 pairs](raw/sweep.json) matched, with Rust dispatch required.
  Cases can repeat. This samples the mantissas and assumes the TT arithmetic
  branch for the sweep. The public tests cover the other scales.
* The [Fermi worker](experiment.py) records both component byte hashes,
  shape, strides, owner type, flags, cache keys, input state, metadata,
  logs and warning observations as applicable. Prepared operations check
  owned storage. The pipeline checks detached columns, sky coordinates,
  row order and selection. The [raw FITS cross-check](../development239/oracle.py)
  reads known field offsets, constructs a separate `TimeDelta(format="sec")`
  path and compares all time hashes. A long-double calculation against
  the file epoch found a maximum absolute residual below 9 picoseconds
  [on these rows](raw/oracle.json). The alternate path still shares
  Astropy arithmetic. These hash checks assume SHA-256 collision resistance.
* [H.E.S.S. observations](hess.py) exercise Gammapy's own reader, repeated
  mutations, metadata identity, position and time edits, sky separations,
  independent storage and warnings. The compared observations include
  all four files and reuse the previous installation's stock observations.
* The optional-dependency run covers the 23 cases that initially skipped.
  The nine expected failures and one deselected remote case remain outside
  the passing counts. Small upstream fixtures can exercise delegation.

## Format identity

The [initial comparison](format-types.py.txt) checked the exact
`type(epoch._time)` across classes. [Forty of 240 cases](raw/format-types.xml)
differed before doing arithmetic. For ISO, ISOT, YDAY and datetime64,
`rastropy.time.Time` deliberately uses local formatting subclasses.
The class returned by the local format registry is observably different.
Code inspecting those classes can distinguish the two implementations.

[The second check](test_formats.py) names and verifies each expected
class, including its inheritance, before comparing the two parts, format,
precision, sample rendered values, storage, source cache and edits,
warnings and exception types and messages. It covers forward and reversed
addition, subtraction, incompatible units and invalid reverse subtraction,
using both byte orders. [All 240 cases](raw/formats.xml) passed those
checks. It also asserts that these four local formats delegate arithmetic
and that original Astropy instances in the scope reach Rust for all
twelve eligible formats. This leaves the class differences intact.

## Limits on state parity

The [previous wheel](../development239/PROOF.md) saw a sporadic
time-series guard failure. The [current complete suite](raw/complete.log)
and [isolated tests](raw/ambient.log) passed. A separate [stress trace](raw/ambient.json)
still saw x87 instruction/data-pointer metadata change on 5 of 1,536 guard
calls, 97 plain loops and zero empty or explicit-restore controls. Only one
of those five guard changes had a recorded context switch. The [C controls](raw/control.csv)
saw 887 changes in 1,024 sleeps and zero with explicit restoration.
This remains an open question about ambient machine state. The trace does
not isolate the cause or imply a numerical mismatch in the photon results.

The comparison omits arbitrary monkeypatches, concurrent scope changes,
inspection of transient bindings, allocator failures, instruction-level
status flags and the full set of private or plugin-defined formats.
Scheduling, externally altered inputs and differences across CPU builds
are outside these claims.
