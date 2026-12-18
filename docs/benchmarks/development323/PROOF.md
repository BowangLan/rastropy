# What is established for decimal SkyCoord input

[Public tests](../../../tests/test_coordinate_text.py) ·
[Astropy parser](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/sky_coordinate_parsers.py) ·
[Astropy lexer](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/angles/formats.py) ·
[Rust](../../../rust/src/angle_parse.rs) ·
[Adapter](../../../src/rastropy/_coordinate_text.py)

## Admitted input

Assume the [angle scope's runtime, ownership and numeric controls](../../angle-parsing.md),
including the unmodified Astropy 7.2.4 parser and conversion functions,
CPython 3.12 on x86-64 Linux, NumPy 2.5.5, PyERFA 2.0.1.5 and ordinary
nearest-even rounding. Assume no concurrent mutation or allocation failure.

The new route accepts one positional argument and explicit degrees for
both axes. Use default ICRS and copy semantics. It requires 256 to one
million pairs in a built-in list or tuple of exact strings or a
one-dimensional native aligned contiguous NumPy Unicode array. Pair
width is at most 32 code points. A row has two fixed-point ASCII numbers
separated by one ASCII space. Each field has 1–3 integral digits, a point
and 1–12 fractional digits. A leading plus is optional. Only declination
may have a leading minus. Require 0 ≤ RA < 360 and −90 ≤ Dec ≤ 90.
NumPy trailing null padding is ignored. Embedded nulls with data after
them and nulls in Python strings are excluded.

## Conditional equivalence of the arithmetic

* The one separating space gives Astropy exactly two tokens. The lexer
  recognizes each unsigned magnitude as a decimal float. The grammar
  applies a separate sign. No unit suffix or direction is present.
* After zero digits the accumulator is zero. Appending digit d to a
  prefix of value v gives 10v + d, exactly the value of the new prefix.
  The largest possible value after k digits is 10ᵏ − 1. At k ≤ 15 this
  is below 2⁵³. Every intermediate fits in u64. The divisor 10ᵖ for p
  fractional places and the scaled range checks also fit. Integer
  comparisons therefore implement the exact rational limits.
* Both operands convert to binary64 exactly. Assuming a correctly rounded
  binary64 division and correctly rounded CPython decimal conversion, the
  single division and the reference parser round the same rational to the
  same bits. Negation is exact and preserves a minus on zero. A nonzero
  magnitude is at least 10⁻¹². The largest admitted longitude is below the
  rounding midpoint to 360, so no wrap is needed. Both poles are exact.
  [Executable bounds](prove.py) check the induction bounds and all 36
  integral and fractional width combinations. The rounding assumptions and
  correspondence between this argument and compiled code remain assumptions.
* For each accepted row the two output vectors grow once in input order.
  The native function copies the complete aligned input before releasing
  the GIL. A failed parse discards both vectors. No partially converted
  coordinates or overrides are passed to the caller. The original Astropy
  constructor receives the original arguments on a declined decimal batch.

## Tested behavior and gaps

The tests compare stock Astropy with the scoped constructor and the local
subclass, including coordinate bytes, units, array bases, class and frame
attributes, lexer text and position, normalizer cache counts, input
immutability, warnings and exception messages and causes. They exercise
poles, signed zero, angular and text width boundaries, disabled acceleration,
layout, altered bindings and invalid rows at the start, middle and end.
The deterministic 12,288-pair test also rounds independent exact fractions.
An early version of this test truncated some 33-character rows when packing
a 32-character array. The test now checks the width before packing and
separately requires delegation for an untruncated 33-character row.

The adapter still parses first and last fields and replays normalizer
accesses. Cache and lexer agreement is empirical. There is no proof for
all hidden PLY state, floating-point status flags, reflection, tracing,
allocation errors, concurrent mutation, other versions or every malformed
input. The local subclass retains distinct identity. Use the explicit
scope with Astropy imports when class identity matters.

The [complete shard replay](full.json) compared three independent
interpreters on 899,259 derived pairs. It required matching SHA-256
digests for both ICRS and both Galactic component buffers and compared
complete output files directly. The [timed runs](REPORT.md) repeated
these digest checks on smaller prefixes. The four angle digests and
file comparisons are evidence on these data. They establish no population
frequency for this workflow and no guarantee for other machines.
