# Time scales and date splitting

[Adapter](../../../src/rastropy/time/_scales.py) ·
[Numerical code](../../../rust/src/time_scale.rs) ·
[Domain](../../time-scales.md) · [Differential tests](../../../tests/test_time_scales.py)

## Scope of the claim

We target CPython 3.12, Astropy 7.2.4, NumPy 2.5.5, PyERFA 2.0.1.5
and ERFA 2.0.1 on the tested x86-64 Linux build. All four computational
tasks compare the bytes of **both** Julian day components. Equality of
their rounded sum alone would hide errors. We have conditional arithmetic
and indexing results plus differential evidence. Equivalence for every
input and complete Astropy behavior remains open.

Assume ordinary library methods and registries, valid NumPy storage,
unchanged arrays during a call, no tracing or concurrent leap table,
floating-point or binding changes, and sufficient memory. Arithmetic
requires round-to-nearest-even binary64 with gradual underflow, individual
rounding, and masked exceptions. The scope checks the runtime and floating
controls. The GIL remains held while Rust borrows NumPy buffers. The code
creates separate NumPy-owned output arrays and never publishes a partial
result. Floating-point exception flags, timing of allocation failures,
thread scheduling, unusual descriptors and private monkeypatches have
no parity claim.

## Time state

Astropy owns attribute lookup, replication, cache keys, assignment,
invalidation, write protection and scale errors. The local class
intercepts the request to change the scale of the replica. The opt-in
scope also installs a temporary implementation on Astropy's original
Time class. Inputs outside the checks go through the original inherited
method. A successful conversion calls the existing registered format
constructor with both arrays, the requested scale, precision, input and
output subformats, and `from_jd=True`. The old format is replaced only
after that constructor returns. A new scope never clears cached dates.

The separate numerical hook covers the three `day_frac` references in
Astropy's core, format and utility modules. It checks dtype, shape,
layout, divisor, optional factor and input range. An unsupported scale can
still reach this hook through conventional Astropy arithmetic. Original
TimeDelta, FITS, Table, EventList, datetime and unit classes retain their
behavior. Bindings are visible across threads. Dispatch requires ownership
of the current context on the main thread. At exit, only bindings still
owned by the scope are restored. The original scale method was inherited,
so restoration removes the temporary class attribute.

## Reviewed arithmetic

* The two-part split follows [Astropy's time arithmetic](https://github.com/astropy/astropy/blob/v7.2.4/astropy/time/utils.py).
  The leading sum and its residual are kept separately. Optional division
  by one or 86,400 retains the quotient correction. Both divisors have
  a zero low part when split at 27 bits. Keeping the two zero products
  also preserves sign information. A bias of 2⁵² applied to the absolute
  value rounds to an integer with ties to even, then the original sign is
  restored. For the admitted inputs the absolute leading sum is at most
  2⁴⁴, well inside this method's range. The excess correction uses the
  residual sign at exactly half a day. No input or output rounding to a
  decimal precision is introduced.
* For a scale change, the first date part n is integral and the second
  lies within ±0.5 day. TT differs from TAI by 32.184 seconds. The TT
  and UTC routes preserve the intermediate TAI fraction without an
  extra normalization. The UTC route probes the active ERFA calendar
  and [offset function](https://github.com/liberfa/erfa/blob/v2.0.1/src/dat.c)
  at midnight and noon. It declines nonzero status codes, drift, offsets
  outside the integer range 0 through 128 seconds, or adjacent jumps
  greater than one second. Inputs straddling leap days need separate
  offsets. Testing the table once at import would miss later updates.
* In [ERFA's Julian calendar calculation](https://github.com/liberfa/erfa/blob/v2.0.1/src/jd2cal.c)
  an integral first part has zero fractional residual. Let u be the
  second part. For −0.5 ≤ u < 0.5 the fraction of the civil day is
  the binary64 result of 0.5 + u. When this rounds to one the clock
  rolls to zero on the next day. For u ≥ 0.5 use u − 0.5 and the
  next day. For u < −0.5 use (u + 1) + 0.5 and the preceding day.
  The tests probe immediate floating neighbors of those boundaries.
* For civil fraction f and midnight offset d in seconds, let j be
  tomorrow's offset minus d. The computation retains the grouping
  `start + (f * ((86400 + j) / 86400) + d / 86400)` with start equal
  to −1.5, −0.5 or 0.5. This is the post-drift case of
  [UTC to TAI](https://github.com/liberfa/erfa/blob/v2.0.1/src/utctai.c).
  [The inverse](https://github.com/liberfa/erfa/blob/v2.0.1/src/taiutc.c)
  runs all three correction steps. The large date component stays
  integral throughout. The final small part can require at most one
  carry. Half-day ties choose an even integral Julian day. When a carry
  is needed the subtraction of one from the absolute fraction is exact
  by the factor-of-two subtraction bound.

## Machine-checked implications

[The six solver queries](proof.py) check that each premise set is
satisfiable before asking for a counterexample. Each returned
[unsatisfiable](raw/proof.json). Within the stated integer domain, the
table includes both neighbors and their following midnights, and every
flat element's eight bytes fit in the logical array span. Over reals,
the final carry preserves the date and gives a normalized fraction with
the required tie parity. TT initialization fits within ±0.501 day.
One inverse step stays inside ±0.51 day, so this bound applies by
induction. Forward conversion through TT remains inside the same range.

The arithmetic queries assume the civil fraction plus its midnight
differs from the input by at most 2⁻⁴⁸ day, the forward calculation
has at most five such units of rounding error and each inverse correction
has at most two. The slack exceeds a binary64 spacing for numbers of
magnitude below four. The integer seconds in the numerator of the rate
are exact, and the ratio's rounding error is multiplied by at most one.
These are bounds on intermediates. The solver does not prove IEEE
instruction selection, ERFA's calendar reduction, NumPy ownership,
the adapter's guards, or equality of all observable states.

## Empirical checks and gaps

[The raw-pair study](stress.py) compared 1,917,013 inputs per directed
scale pair, including 20,781 consecutive integer days with boundary
probes and 400,000 seeded random fractions. It also compared six million
date splits across signs, exponent ranges, signed zeros, near ties and
all three divisor choices. [All 17,502,078 pairs](raw/stress.log)
matched byte for byte. The comparator uses ERFA and Astropy directly,
so correlated reference errors remain possible.

[The public tests](../../../tests/test_time_scales.py) additionally
exercise the selected formats, both imports, shaped arrays, locations,
caches before and after mutation, write failures, exceptional exits,
bound aliases, copied contexts, masks, table replacement, disabled mode,
pre-1972 dates, dubious years and unsupported scales. They compare
exception types and messages and warning categories, text and source
locations. The upstream suites include small inputs that naturally
fall back. Synthetic leap-second cases cover the second where the
real week has no recorded event.

[An independent clock calculation](oracle.py) reads mission times
and selected columns by raw FITS byte offsets. It reconstructs the
saved Julian arrays with a separate Astropy TimeDelta call and matches
the recorded hashes. A separate equation using extended precision
then converts the two parts back to elapsed mission seconds. It uses
the two applicable UTC offsets and an 86,401-second final day of 2016.
The time-window bounds are applied directly to mission seconds for the
ID and column checks. This tests physical consistency within one
nanosecond. Reference versus candidate comparisons still require exact
component bytes. The check covers event data, units and clock fields.
It omits arbitrary private Gammapy metadata, full instrument calibration,
barycentric corrections and downstream spectrum fits.

The [first test run](raw/focus-first.log) exposed ambiguous NumPy truth
testing in the cache comparator. It now records mask bytes and layout.
The [first reference attempt](raw/reference-first.log) called the
unsupported Quantity byte exporter. It stopped before timing. The
corrected observer records the unit and exports the underlying ndarray
separately. No timed round was replaced.

## Final build

The [strict lint run](raw/clippy2.log) passed after changing a negated
floating-point comparison to the equivalent positive admission test.
The [patch](raw/lint.patch) records that change to the measured source.
[All 179 Rust tests](raw/rust2.log) passed again. The [release comparison](raw/postcheck.json)
matched all 64 installed files byte for byte, including the Rust extension.
The [fresh wheel stress test](raw/replay-stress.log) also reproduced
the original numerical check counts. The original source and test
archives remain unchanged.
