# Numeric time strings

[Usage](../../time.md#parsing-and-formatting-numeric-timestamps) ·
[Python dispatch](../../../src/rastropy/time/_text.py) ·
[Rust](../../../rust/src/time_text.rs) ·
[Differential cases](../../../tests/test_time_text.py)

The [Astropy time guide](https://docs.astropy.org/en/stable/time/#custom-string-formats-with-strftime-and-strptime)
describes the public API. The behavioral reference here is
[Astropy 7.2.4](https://github.com/astropy/astropy/blob/v7.2.4/astropy/time/core.py#L2066-L2168).
The SunPy [CDAWeb client](https://github.com/sunpy/sunpy/blob/v8.0.1/sunpy/net/cdaweb/cdaweb.py#L86-L109)
uses both `Time.strptime` and `.iso` when building a file list.

## Accelerated cases

Use the synchronous main-thread scope for existing Astropy classes. It
temporarily wraps two methods, the ISO Python reader and calendar output.
It restores descriptors it still owns on normal or exceptional exit. A
previously captured bound method may bypass the wrappers. The local class
uses the same helpers directly. Scopes require exclusive use of patched
attributes. Workers and unrelated contexts delegate through the wrappers.

The new numeric routes check Astropy 7.2.4, PyERFA 2.0.1.5, NumPy 2.4.6
or 2.5.5, little-endian 64-bit indexing and live bindings. Batches have
256 to 4,000,000 elements and one to six dimensions. The array routes
require native aligned C-contiguous plain arrays. Homogeneous flat lists
and tuples of exact strings or bytes also work with `strptime`.

* **Custom input.** ASCII with fixed-width `%Y` or `%y`, either `%m` and
  `%d` or `%j`, and optional clock fields from `%H` through `%M`, `%S`
  and `%f`. Require each field at most once, with no gaps in the selected
  clock fields. A final fractional field takes one to six digits. Literal
  text can follow. The native reader checks every row, year 1–9999, actual
  month lengths, zero-based hour and minute and seconds 00–61. ERFA
  handles the meaning and warnings of second 60 or 61. Astropy's ISOT
  parser must be enabled. Supported options are scale, precision and
  output format.
* **Direct input.** Once Astropy selects the Python ISO or ISOT reader,
  recognize UTC `YYYY-MM-DD[T or space]hh:mm:ss.fZ` with one to nine
  fractional digits and the matching separator. Keep the caller's parser
  configuration, including forced C-parser failures. Require the ordinary
  NumPy error configuration and a supported floating-point environment.
* **Custom output.** Linux, numeric fields as above, printable ASCII
  literals, `%%`, no `%%f`, ordinary float64 Julian date parts, first
  part 2,100,000 through 5,000,000 and second within ±1. This keeps
  years four digits. Precision ranges from zero through nine. Limit
  patterns and string widths to 96 and rendered output to 128 million
  characters. The existing ISO output route can reuse identical dates.

An unsupported batch goes back to Astropy. In particular, a malformed
row invalidates the entire native attempt before any successful row can
escape. This preserves support for variable widths, locale-specific
formats, unusual input types and their original first failures.
`RASTROPY_DISABLE_ACCELERATION=1` disables these routes.

## Reasoning and remaining obligations

**Structural arguments.** A dictionary entry contains an earlier row
number. A code is reused only after complete byte equality, including
both Julian date parts when present. Induction over input rows therefore
gives `input[first[code[i]]] == input[i]` bit for bit. Hash collisions
cannot combine distinct values. Exceeding 32 probes or the cardinality
limit `min(n // 8, 65536)` discards the entire mapping. Expansion uses
fresh arrays in original order and retains no dictionary across calls.

Fixed-width digits give the same base-ten integers as an exact match.
The two-digit year split is 68/69. For an ordinal date subtract whole
months until the residual fits, preserving the sum of skipped month
lengths and residual. The Rust tests enumerate a full Gregorian
400-year cycle. Padding a decimal fraction on the right preserves its
rational value. For the UTC reader the numerator and denominator up to
10⁹ are exact in binary64. Correctly rounded division and correctly
rounded decimal parsing give the same fraction under round-to-nearest.
Addition to whole seconds is a separate operation in both paths.

**Reference-dependent steps.** Custom parsing creates the same U30
intermediate text with six fractional digits, then uses the live
ISOT constructor. After validation we run the bundled parser twice.
With a stable locale, a cache miss can create a sixth entry, the next
call can clear it, and further calls with that pattern are hits.
Output uses Astropy's replication, ERFA's actual calendar fields and
the selected precision. Repeated dates can be converted once only
when every raw ERFA status is zero. A nonzero status restores full
multiplicity before the public warning or failure path. Warnings,
cache transitions, output format changes, mutability and memory layout
are checked empirically.

**Limits.** These are conditional arguments and finite tests. They assume
unchanged built-in classes, parser and ERFA bindings, stable leap-second
tables, standard Linux numeric formatting and ordinary floating-point
semantics. They do not establish general Python equivalence, identical
tracebacks or warning source lines, equivalence under tracing, unusual
locale changes, concurrent mutation, custom class patches or memory
exhaustion. The route tests cover specific examples of unsupported
hooks. Keep the Astropy backend for unqualified environments.
