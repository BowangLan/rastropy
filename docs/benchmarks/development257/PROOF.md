# Python time objects and durations

The oracle is the installed Astropy 7.2.4 implementation of
[TimeDatetime and TimeDeltaDatetime](https://github.com/astropy/astropy/blob/v7.2.4/astropy/time/formats.py).
[Astropy's time documentation](https://docs.astropy.org/en/stable/time/index.html)
and [TimeDelta API](https://docs.astropy.org/en/stable/api/astropy.time.TimeDelta.html)
motivate the operations. [Astroplan's observer](https://astroplan.readthedocs.io/en/latest/_modules/astroplan/observer.html)
uses calendar exports. The [source scan](raw/sites.json) has 42 candidate
attribute accesses across three of ten distributions. It includes
unrelated receivers. Neither the scan nor the benchmark measures how many
astronomers use these calls.

## Conditional reasoning

* Original public methods retain type, format and scale validation, masking,
  single-value returns, the format cache and assignment. The conversion
  hook acts on the validated arrays. An unsuccessful output probe publishes
  no partial array. Astropy then recomputes the whole operation. There is
  no cache of result objects in Rust. The [guide](../../time.md) defines
  the input and environment checks.
* Calendar output calls the same ERFA ufunc at six decimal places.
  The ordinary zero-status branch requires no warning translation.
  Its year, month, day and four clock fields feed the same CPython type.
  An actual leap second or nonzero status returns to the original method.
  With unchanged default zero-offset Astropy TimezoneInfo, the UTC
  instant is unchanged by substituting the UTC singleton as the source.
  The target remains the caller's zone. Fixed offsets and named zones use
  CPython's own astimezone, including fold selection. For UTC itself the
  destination fields already match. On input, removing a zero UTC offset
  leaves exactly the same fields, including for a folded UTC datetime.
  Astropy ignores fold after removing the timezone. The implementations
  form seconds in the same order and use ERFA dtf2d and day_frac.
* For a normalized Python duration the day quotient is its signed days
  field. Its remainder in microseconds is `seconds * 1000000 + microseconds`,
  in [0, 86400000000). Both integers and the divisor are below 2⁵³.
  Thus converting them to binary64 loses no bits. Under correctly rounded
  division the quotient agrees with the Python timedelta ratio.
  Both directions use the two-sum day split with the half-day correction
  from [time_scale.rs](../../../rust/src/time_scale.rs).
* On export the fractional part is multiplied by 86400, then 1000000.
  Adding 2⁵² to the absolute value in this bounded range rounds to the
  nearest integer on the unit-spaced binary64 grid. Subtraction is exact
  and restoring the sign implements ties to even for both signs. Adding
  whole days cannot change tie parity because a day has an even number
  of microseconds. Euclidean division therefore gives the unique normalized
  days, seconds and microseconds tuple, including negative values. Outside
  Python's day limits Astropy constructs the exception.

These arguments assume valid NumPy buffers and Python objects, round-to-nearest
binary64, normal CPython and ERFA behavior, no arithmetic reassociation,
unchanged dependency internals, no concurrent mutation or overlapping
scopes, and enough memory. The bounded integer decomposition follows
algebraically. Code generation, ERFA, CPython, NumPy's normalization
and every possible input pair have no end-to-end formal proof here.

## Empirical checks and gaps

[The differential tests](../../../tests/test_time_objects.py) exercise both
public classes and the local Time subclass. Observations include exact
Julian bytes, shapes, flags, base chains, mutations and cache invalidation,
zone identity and fold, warnings in order, exception types and messages,
scope restoration, repeated calls, replaced dependencies and disabled
acceleration. [Buffer checks](../../../tests/test_native_buffers.py) also
cover deliberately unaligned object arrays.
[Upstream replay](upstream.py) runs eight suites in fresh processes.
Both [stock](raw/upstream-A.json) and [scoped](raw/upstream-C.json)
produced the same digest over the ordered test outcomes. One remote
case was deselected. Skips and expected failures supply no passing proof.
Upstream tests can exercise the fallback.

The warning source line, full traceback, low-level floating-point status
flags, allocation timing and foreign callbacks are outside the comparison.
The local Time subclass and replacement methods are observable through
introspection. A scope temporarily changes global class attributes even
when a different context calls the original. Ordinary copied contexts are
not task isolation. Use a synchronous main-thread region. Unusual timezone
implementations, aliases retained across reloads, hostile monkeypatching
and conflicting patches require separate validation.

## Checked arithmetic

[proof.py](proof.py) with Z3 4.15.4 found the negation of each of
[56 claims](raw/proof.json) unsatisfiable. The solver checks that each
set of premises is satisfiable first. The integer model quantifies over
day values between ±2⁴⁵ and rounded microseconds between ±86400000000,
including both endpoints. It checks the day addition fits int64, the
canonical remainder constraints, reconstruction, uniqueness, the Python
day limit, parity, and the range of integer operands for the ratio.
Integer multiplication in the proof is unbounded. The implementation
never forms total microseconds over the entire duration in int64.

For nonnegative binary64 inputs smaller than one half, including
subnormals, addition of the bias must produce the bias. For exponents
−1 through 45 the solver uses every possible 52-bit fraction and
compares the biased sum with a quotient and remainder definition
of nearest-even rounding. A separate query checks subtraction of
the bias for all integral magnitudes below 2⁴⁶. Together these queries
cover the required magnitudes through 2⁴⁵. Sign restoration, including
negative zero, follows from copysign. The solver does not model sign
restoration or the Rust compiler. Direct attempts to check the whole
floating-point expression at once timed out. Splitting at the bias
addition and by exponent resolved the queries.

```sh
dir=docs/benchmarks/development257
mkdir -p benchmark-results
uv run --locked --no-sync --with z3-solver==4.15.4.0 python "$dir/proof.py" > benchmark-results/proof257.json
cmp benchmark-results/proof257.json "$dir/raw/proof.json"
```
