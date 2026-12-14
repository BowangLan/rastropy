# What the datetime64 tests establish

The contract is the observable behavior of Astropy **7.2.4** in the
locked environment. For successful construction, compare all binary64 bits
of both components, their shapes, strides, mutability, ownership and lack
of aliasing. Also compare scale, format, precision, subformats, mask,
cache transitions and the original input. Equal sums of the two parts
would hide substantial errors. For delegated cases compare the exception
type and message and the sequence of warning categories and messages.

The [reference format](https://github.com/astropy/astropy/blob/v7.2.4/astropy/time/formats.py)
converts ordinary datetime64 input to byte strings. It parses these as
calendar fields, calls [ERFA](https://github.com/liberfa/erfa/blob/master/src/dtf2d.c)
and uses [day_frac](https://github.com/astropy/astropy/blob/v7.2.4/astropy/time/utils.py).
The [replacement](../../../rust/src/time_input.rs) skips this string conversion.

## Deductions under stated assumptions

Let t be a step-one integer count, p the number of ticks per day, d its
Euclidean quotient and r its Euclidean remainder. For the accepted positive
p, d and r are unique, t = dp + r and 0 ≤ r < p. This also holds before
1970. Splitting into days and subday counts cannot overflow. The nanosecond
rate is the largest p and is less than 2⁴⁷. Minute-to-second products are
under 86,400. A checked subtraction and slice access enforce UTC bounds.
The day range [−719162, 2932896] makes d + 2440588 an exactly representable
integer. The minimum signed 64-bit sentinel always rejects.

Assume the same proleptic Gregorian epoch and 86,400 nominal seconds per
NumPy date. A valid positive UTC leap changes the denominator to 86,401.
NumPy cannot represent 23:59:60 as an input timestamp. The last
representable second of a leap day is still 23:59:59. For UTC the wrapper
asks the **active** ERFA ufunc for noon of each day in the covered span.
It checks the date, status and fractional value against the two allowed
noons. Nonzero statuses, drift-era dates and unfamiliar denominators are
delegated. For other supported scales ERFA uses 86,400 for this parsing
operation. There is no time-scale conversion here.

Assume round-to-nearest ties-to-even binary64 with correctly rounded
division and decimal parsing, preserved operation order and standard ERFA
behavior. The fractional numerator and denominator are exact binary64
integers. Their quotient and the decimal text represent the same rational
before rounding. Adding the integer second field first, then the hour and
minute component, preserves ERFA's addition order. Division by the day
length yields its fractional day f. Reassociation would need a separate
proof and is disabled in the measured build.

Write N = d + 2440588. The unnormalized pair is (N − 0.5, f).
At midnight f = 0, the nearest-even integer is N when even and N − 1
otherwise, with residual −0.5 or +0.5. For a nonzero remainder the exact
time is at least 1 ns from both midnights. Binary64 rounding in the
seconds addition is at most half an ulp at 86,400, less than 8 ps.
Division contributes less than 5 ps in elapsed time. These bounds
leave the normalized value strictly between the two half-day limits.
The nearest integer is N even if summing the large and small parts in
one double would lose this distinction. The residual rounds as f − 0.5.
The equivalence of this reduction with the pinned compensated
normalizer assumes its error-free summation and boundary corrections
operate as specified. There is no unconditional proof over compiler,
ERFA, parser or floating-point environment variations.

## Empirical checks

* [Differential tests](../../../tests/test_datetime64_input.py) compare
  direct calls and calls through previously imported Astropy aliases.
  They exercise six resolutions, eight scales, every midnight from 1972
  through 2025, positive leap boundaries, admission sizes, serialization,
  masking, view layouts, warnings and errors. They check restoration after
  exceptions, nested scopes, backend selection and copied thread contexts.
* [A separate process](differential.py) compares 405,504 input positions on
  each route. It includes extreme TAI years and the nanosecond range, then
  adds one synthetic UTC leap to ERFA and restores the original table in
  a finally block. The same timestamps change and return to their original
  bits. No synthetic leap is installed by the library.
* [Upstream tests](upstream.py) change only the Time import. The first run
  exposed a registry bug. A deep copy of the live mapping was still live.
  Clearing it during teardown destroyed the snapshot and broke three
  later tests. The HDF5 case was skipped in both arms. The
  [fix](fixed/change.diff) materializes independent copies and maps local
  entries back to their original classes on restoration. The
  [regression](../../../tests/test_time_registry_copy.py) checks both
  registries. With the pinned HDF5 dependency all 26 selected tests pass on
  both sides. The 283 deselected tests are outside this replay.
* The [auditor](verify.py) regenerates irregular input clocks from the seed,
  checks the two-part normalization, and reconstructs elapsed picoseconds
  with extended precision in blocks. It uses the known 2016-12-31 leap,
  independent of the runtime ERFA table. The 30 ps bound is a separate
  physical check. Cross-implementation comparisons still require identical
  bytes, including the sign bit of zero.
* The auditor decodes the pinned FITS binary table directly as big-endian
  doubles and floats. Both flux channels match bitwise after byte-order
  conversion. Relative to rounding the raw floating seconds directly to
  nanoseconds, the SunPy index differs by one nanosecond at 543 rows.
  Both implementations have exactly the same index at every row. The first
  sample is on June 6, just before the nominal June 7 start. The independent
  peak comes from the maximum in the original long-wavelength channel.

## Boundaries and open obligations

The accelerated input requires the [documented guards](../../time.md#reading-datetime64-arrays).
Unchanged Astropy owns non-admitted operations. No claim covers arbitrary
monkey-patching before import, simultaneous mutation of shared input or
ERFA state, resource exhaustion, or alternate rounding modes. Code that
inspects the exact class or private mapping sees the local subclass or
registry view. The scoped API preserves the original public class, and its
temporary class attributes remain inspectable by other threads. Cache
contents created inside a scope intentionally survive it. Concurrent
overlapping edits to those class attributes are unsupported.

These are finite comparisons and conditional arithmetic arguments.
There is no machine-checked proof across all representable arrays,
serializers, platforms or upstream versions. The artifact verifier checks
consistency and detects changes relative to retained digests. It cannot
authenticate the original host or reconstruct live array ownership from
saved NPY files.
