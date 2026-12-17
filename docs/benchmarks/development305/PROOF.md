# What the Julian date checks establish

The reference is the installed Astropy 7.2.4 implementation. Follow
[TimeNumeric, TimeJD and TimeMJD](https://github.com/astropy/astropy/blob/v7.2.4/astropy/time/formats.py),
[the decimal helpers and day_frac](https://github.com/astropy/astropy/blob/v7.2.4/astropy/time/utils.py)
and [TimeBase.to_value](https://github.com/astropy/astropy/blob/v7.2.4/astropy/time/core.py).
The corresponding code is in [Rust](../../../rust/src/time_scale/julian.rs),
[the decimal guards](../../../src/rastropy/time/_julian.py) and
[the time scope](../../../src/rastropy/time/_scales.py).

## Supported calls and assumptions

* Use either the local Time class or the original class within
  `accelerate_time_scales()`. Execution requires the existing numerical
  profile including CPython 3.12, NumPy 2.5.5, PyERFA 2.0.1.5, ERFA 2.0.1,
  the main thread, default NumPy error modes and supported hardware
  with round-to-nearest, ties-to-even. Assume ordinary initialized classes,
  standard NumPy operations, unmodified numeric conversion functions and
  no concurrent mutation of the inputs or bindings.
* Input after Astropy array preparation is a single native, C-contiguous
  ordinary Unicode or byte array with one to six dimensions, 4,096 through
  16,777,216 values and at most 32 characters per element. The grammar is
  an integer and optionally a dot followed by 1–19 ASCII digits. Whole
  parts span 2410001–2499999 for JD and 10000–99999 for MJD. Terminal zero
  padding is allowed. No leading zero, sign or whitespace is consumed.
  The input selector is `*` or the matching `str` or `bytes`.
* Output uses matching contiguous binary64 arrays, integral `jd1` from
  2410001 to 2499999 and finite `abs(jd2) <= 0.5`. Output admission is
  independent. For example, MJD 10000 at midnight has an even `jd1`
  outside the output domain. Astropy then performs the export.
* The format is standard JD or MJD. Output subformats `str` and `bytes`
  include property access when `out_subfmt` selects either. No timescale
  or leap table is changed. A different decimal rounding mode, clamping,
  narrow exponent limits or traps for inexact, rounded or float operations
  result in delegation. The reference sets local precision to 34 even
  when the caller uses a different precision.
* Calls with a mask, two input arrays, invalid or unsupported values,
  a changed registry, unmatched options or unsupported layout can reach
  the original methods. A failed parse discards both output arrays and
  runs the original conversion on the **entire** input. Astropy selects
  the failing row and constructs the exception. Independent acceleration
  of ordinary day arithmetic can still apply inside those methods.

## Arithmetic argument

For the input grammar `Decimal` stores the digits exactly. Let `n` be
the fractional digits interpreted as an integer and `s = 10^width`.
Round the integer day up when `2n > s` or when `2n = s` and the day is
odd. Subtraction leaves a signed numerator with magnitude at most
`s/2`. It fits the 34 significant digits available in the reference.
The denominator has at most 45 significant binary digits because powers
of two factor out. Hardware division suffices when the numerator also
fits 53 bits. For larger numerators, shifting by the bit-length difference
plus 53 puts the quotient in `[2^52, 2^54)`. Halving the dividend and
quotient when necessary leaves 53 significant bits. Comparing twice
the remainder to the divisor and testing the low bit gives the nearest
even binary64, including carry. The intermediate product fits 128 bits.
The full date never passes through a single float.

The general path runs the same compensated sum, nearest-even day
selection and half-day correction as `day_frac`. MJD repeats this after
adding 2400000.5. For 16 places, a fractional distance from a half-day
boundary is zero or at least 1e−16. The first split therefore preserves
the rounded integer and the representable remainder. For a nonzero
fraction of an MJD day, the nearest Julian noon is the whole MJD plus
2400001. Adding ±0.5 to the residual produces the same rounded difference
from that noon. Even when the preliminary sum rounds to a midnight,
the smallest nonzero offset exceeds half the larger binary64 spacing at
0.5. The compensated correction can distinguish its side. Exact midnight
uses the ordinary split. These claims depend on the compensated-sum
contract and IEEE arithmetic.

For output, write the absolute nonzero normal residual as `m × 2^(e−52)`.
Multiplying by `10^16` yields `m × 5^16 / 2^(36−e)`. The numerator is
below `2^91`. Shifts above 91 and subnormal values round to zero at the
requested precision. Let `q` and `r` be the integer and fractional parts
of the scaled magnitude. For D digits before the point, the first decimal
round has `g = 10^(18−D)` subdivisions of one final unit. It creates
a midpoint exactly when `|2r−1| × g ≤ 1`. Equality is included because
the midpoint has an even grid index. The second round then chooses the
even neighbor. Otherwise the original side of the midpoint determines
the result. Both integer and half-integer bases are even multiples of a
final unit. Thus sign reflection and the base offset preserve both ties.
The implementation uses integer division to bound this band exactly.
It strips trailing zeroes down to one decimal place. At zero residual
this produces the same decimal spelling as Python's short float string
for these whole or half days.

## Machine-checked statements

[prove.py](prove.py) asks Z3 to find counterexamples on nonempty domains.
Eleven checks cover all 64-bit inputs to the eight-digit validation mask,
two local lane folds, the 16-place integer split, three quotient
renormalizations, two decimal midpoint rules over real fractions and
two carry and digit-range identities. The solver establishes these
mathematical models. It does not interpret Rust, verify compilation,
prove the compensated floating-point algorithm or verify Python dispatch.

## Empirical checks and remaining gaps

* [Differential tests](../../../tests/test_julian_text.py) compare all
  bytes, signed zeros, selected state, ownership, strides, shape, mask,
  cache keys, mutation through a view, subformats, inherited decimal
  behavior, selected exceptions and warning categories and messages.
  Tests construct binary values just inside and outside the midpoint band
  by modular inversion. Every possible byte is tried in each position
  of a 16-digit fraction. The native buffer suite checks layouts.
* [Independent checks](qualify.py) use rational arithmetic for 65,536
  exported strings including subnormal residuals and independent Decimal
  splits for 32,768 19-place dates. The observed run compares all 829,357
  stored pairs and JD strings and measures the error of parsing MJD
  through a single float. See [the observation record](observed.json).
* [The upstream harness](../development277/upstream.py) compares the
  installed time tests twice. It exercises the surrounding time scope.
  Its dispatch record alone supplies no evidence of a text kernel call.
  The dedicated tests and each benchmark's untimed checks establish that.
* Coverage is finite. There is no universal proof of exception traceback
  identity, all context and monkeypatch combinations, memory exhaustion,
  arbitrary custom formats, other NumPy or Astropy releases, or
  astronomical interpretation of the original TOAs. Equal exported
  text also does not imply exact recovery of the raw input digits.
  Both implementations round the sub-day part to binary64.
