# Contract and evidence for coordinate formatting

The target is the behavior of the installed Astropy 7.2.4 with NumPy
2.5.5 on CPython 3.12.16, x86-64 Linux. The mathematical result below
applies to the integer rounding operation. Whole-method equivalence
remains an empirical claim with open obligations.

## Inputs and observable behavior

The [adapter](../../../src/rastropy/coordinates/_format.py) checks
the following conditions before accepting a native result.

* Exact supported classes with ordinary unmodified methods and data.
  The original `SkyCoord` needs the formatting context. The local
  `rastropy.coordinates.SkyCoord` uses the same adapter directly.
  The accepted frames are ICRS, Galactic, FK4 and FK5 with spherical
  or unit-spherical representations and no differentials. The two
  components must be ordinary Longitude and Latitude arrays.
  Distance can be present. Each call uses the frame's
  `represent_as(SphericalRepresentation)`, preserving its cache behavior.
* Standalone formatting in the context accepts exact Angle, Longitude
  and Latitude with C-contiguous data. Sky coordinate components can
  have strides. Arrays have 128 through 4,194,304 elements, with plain
  float32 or float64 storage and no dtype metadata. Both byte orders
  are tested on this little-endian host. As a conservative precheck,
  nonzero magnitudes before conversion must be in [2⁻⁶³, 2⁶³) for
  float32 or [2⁻⁵¹¹, 2⁴⁷⁷) for float64. Astropy converts units before
  promotion to contiguous native float64, retaining float32 rounding.
  The whole native call declines unless each result is signed zero or
  has magnitude in [10⁻¹², 36,000]. This excludes NaNs and infinities.
* The three SkyCoord styles are `decimal`, `hmsdms` and `dms`.
  Through ordinary option values the adapter supports default precision
  and integers 0 through 12, fields 1 through 3, Boolean decimal,
  sign and padding flags and the standard generic, Unicode and LaTeX
  formats including `latex_inline`. The adapter restricts units to
  deg, rad, hourangle, arcmin, arcsec and mas, and handles hour as
  hourangle. It accepts selected textual spellings. Sexagesimal
  separators include the default, strings or tuples up to three pieces,
  subject to a combined 64-byte UTF-8 limit after expansion. NUL and
  malformed UTF-8 decline. Decimal mode requires the default separator.
* Ordinary round-to-nearest, normal Python method resolution, default
  unit and format registries, sufficient memory and no concurrent
  mutation of data or process configuration are assumed. The scoped
  wrappers are visible on the original classes. Their active route
  checks the current context and main thread. The outermost owner
  restores each method it still owns, including after exceptions.
  A disabled backend, unsupported options and unrecognized inputs
  retain the Astropy implementation. A decline can lead to an Astropy
  exception. It is never a promise to accept invalid arguments.

The public comparison includes the exact rendered text, type, shape,
dtype, layout, base ownership, source angle values, units and selected
frame cache state, repeated calls, errors and warnings. The local
subclass has its own identity. The evidence excludes private function
call counts and caches, tracing, temporary allocations, exception
tracebacks and incidental hardware status. Inputs such as concurrently
modified buffers, subclass hooks, nonstandard warning handlers or
custom unit registries require additional analysis.

## Arithmetic arguments

1. **Exact scaling.** For a positive normal binary64 with biased
   exponent E and 53-bit significand M, its exact value is
   M / 2^(1075−E). For p decimal places, multiply M by 10^p exactly.
   The maximum p is 17 for general notation. The product fits in 110
   bits. All admitted shifts are positive. For shifts of at least
   128 the exact result is below one half, so zero is correct. Zero
   and tiny intermediate seconds also round to zero in this branch.
   Otherwise shifts, remainders and the half divisor fit u128.
   The returned integer fits u64 by the fixed and general bounds.
2. **Nearest with ties to even.** Write the scaled numerator as
   2hq + r with h positive and 0 ≤ r < 2h. The only nearest candidates
   are q and q + 1. Their distances in numerator units are r and
   2h − r. Increment if r > h or if r = h and q is odd.
   [proof.py](proof.py) asks Z3 to find a counterexample to six
   properties of this rule over unbounded integers. The
   [checked result](raw/proof.json) is unsatisfiable for each negation.
   The translation of the [Rust expressions](../../../rust/src/angle_format.rs)
   to the integer model is by inspection. Z3 does not verify the binary.
3. **General notation.** The same script checks rational bounds on
   the 17 binary64 decade bins from exponent −12 to 4. With scale
   10^(5−e) each rounded significand lies between 100,000 and
   1,000,000. A carry at 1,000,000 resets the significand to 100,000
   and increments e. Rounded binary thresholds lie within half a
   decimal step at either adjacent precision. A boundary that differs
   from the exact decade therefore renders the decade from either side.
   Choose scientific notation for e below −4 after carry. Inputs cannot
   reach the positive exponent threshold of 6. Strip trailing fractional
   zeros, pad negative exponents to two digits and keep the original sign
   bit even for a rounded zero.
4. **Sexagesimal fields.** Under the usual binary64 operations, taking
   the absolute value then subtracting the integer part reproduces the
   magnitude of a signed `modf` fraction. Scale by 60 twice in sequence.
   For three fields compare rounded seconds with 60 at the requested
   precision, using eight places and trimming for the default. The
   smallest decimal step, 10⁻¹², exceeds one binary64 ulp at 60, so
   rounding back to binary64 cannot turn the adjacent decimal into 60.
   Carry seconds and minutes once. For two fields round the minutes
   upward at 30 seconds. For one field use minutes + seconds / 60 ≥ 30
   without first rounding seconds. Keep the sign independently.
5. **Array traversal.** Both inputs use the same C-order flattening.
   Rust checks shape compatibility, length, alignment, contiguity and
   values before rendering. With the GIL held the iterator reads
   index i from each equal-length input, or only the first when the
   second is empty, and creates independent Python strings. The
   adapter uses a list for one-dimensional SkyCoord, a reshaped Unicode
   array for higher rank and an owning array resized to the input shape
   for Angle. The guard on ordinary C-contiguous standalone arrays
   avoids changing layout on Fortran or strided views.

## Evidence and unresolved obligations

* [Differential tests](../../../tests/test_coordinate_formatting.py)
  exercise signed zero, decimal boundaries, carries, empty separators,
  formats, casts, stride, frame conversions, cache reuse and mutation,
  masks, velocities, invalid combinations, context nesting, class
  replacement and thread boundaries. The [focused wheel test](raw/focus.log)
  passed 517 tests including 361 formatting tests and 156 buffer tests.
  All 173 [Rust tests](raw/rust2.log) passed. Both
  [upstream runs](raw/upstream.log) passed the same 587 cases with
  four expected failures and one remote case excluded. These include
  many calls that stay in Astropy. [Qualification](raw/qualify.log)
  of the rebuilt native digest for the existing MAD tests passed 960 cases.
* [Additional stress checks](stress.py) compare 1,045,492 decimal
  strings against Python format, including 159,744 additional exact
  rational checks of positive ties and their two neighbors at 13
  precisions. These rational checks are a subset of the decimal cases.
  The 52,857 additional public array entries cover three fields,
  carries, half units and multidimensional inputs. See
  [digests](raw/stress.json). At the [size cap](limits.py), every entry
  in two 4,194,304-element outputs matched repeats of a 256-entry
  Astropy block. The [boundary check](raw/limits.json) probed guard
  rejection above the cap and late NaN rejection directly. It did
  not run Astropy's whole oversized slow path.
* **Warnings remain an empirical dependency.** Even finite values
  sometimes raise a NumPy `RuntimeWarning` in the reference vectorized
  formatter here. With invalid operations set to warn and standard
  default or ignore filters, the adapter calls the saved formatter on
  the last standalone angle or the largest absolute converted value
  in each sky component. The former replays the observed final callback
  status. The latter exercises a nonzero leading field when present
  under a filter that coalesces identical warnings. The adapter never
  synthesizes a warning. Other repeated, exception or callback policies
  delegate, and invalid set to ignore needs no replay. The
  [warning matrix](warning_matrix.py) matched 440 default-policy pairs
  with [both zero and one warning](raw/warning_matrix.json), including
  signed zero and carry cases. Warning equivalence for all values,
  alternative NumPy builds or hardware is unproved.
* The [catalog check](gate.py) compared every byte of the unfiltered
  files for both routes with independent Astropy exports. Selected
  files used [separately derived hashes](oracle.py). See
  [expected records](expected.json) and [observations](raw/gate2.jsonl).
  [Consumer probes](consumers.py) compare the text of a Photutils
  diagnostic including exact exception arguments, and two published
  formatting patterns. Full public package behavior remains open.

## Full suite failure retained

The [installed suite](raw/complete.log) had 15,076 passes, 389 passing
subtests and **one failure**. The legacy time-series admission test
observed a difference at byte 22 of the serialized x87 environment.
The [isolated file](raw/guard.log) passed all 19 cases. Neither the
test nor its equality requirement was weakened. An
[interleaved experiment](ambient.py) repeated the
[earlier processor-state investigation](../development229/PROOF.md#open-floating-point-environment-failures)
on this wheel. Of 1,536 attempts per path, the guard had one setup
failure and six state differences, empty controls had two differences,
a Python loop had 121 and an explicit restore after that loop had
zero. [Raw differences](raw/ambient.json) were confined to offsets
22 through 33. Control failures show the phenomenon can occur
without running the guard. They cannot identify the cause of the
full-suite failure or rule out a library defect. Exact restoration
remains unresolved and the full suite remains failed.

## Development history

The first [Rust build](raw/rust.log) lacked a NumPy trait import.
An [interrupted run](raw/first.log) used a forbidden Quantity bytes
operation in the test harness. The [next run](raw/second.log) also
caught a real extra NumPy deprecation warning on shape assignment
and a fixture with an incorrect distance unit. Using owning-array
resize and an explicit three-unit tuple corrected those issues.
[Subsequent](raw/third.log) [runs](raw/fourth.log) passed. The
[first reference attempt](raw/reference-first.log) assumed 23
characters per label instead of 24. The [first gate](raw/gate.log)
incorrectly expected only formatting dispatch even on the local
class, which can also accelerate construction and separation. The
final gate checks this distinction. These corrections preceded the
archived timing study.
