# What changes when Rust reads strings directly?

[Supported calls](../../angle-parsing.md#combined-sky-positions) ·
[Adapter](../../../src/rastropy/_coordinate_text.py) ·
[Native scan](../../../rust/src/angle_parse.rs) ·
[Public differential tests](../../../tests/test_coordinate_text.py)

## Assumptions

The scoped comparison keeps the original Astropy SkyCoord class. Use
unmodified CPython 3.12 on x86-64 GNU/Linux, Astropy 7.2.4, NumPy 2.5.5,
PyERFA 2.0.1.5, the standard unit registry and the scope's numerical and
ownership guards. Assume nearest-even arithmetic, successful allocation,
no tracing, signals or concurrent changes to inputs or bindings.

Only an exact list or tuple with 256 through 1,000,000 rows enters the new
scanner. Each admissible string is an exact built-in str of 1 to 32 ASCII
characters without NUL. The adapter still requires explicit supported units,
ICRS, the default representation and ordinary copy semantics. NumPy arrays
retain their separate parser. The public grammars and fallback rules are
unchanged.

## Equivalence to the previous row representation

For an admitted row of length n, let W be the maximum string length in
the batch. NumPy's previous native Unicode representation stores the n
code points followed by W − n zeros. Both pair parsers take the prefix
up to the first zero and reject any nonzero suffix. The effective row
therefore has exactly n elements.

In the new scanner, before iteration j of the copy loop, slots 0 through
j − 1 contain the corresponding code points. The claim holds initially
for the empty prefix. ASCII has one byte per code point and widening to
u32 preserves its value. Copying byte j establishes the next prefix.
Only the first n slots reach the parser, so values left over from longer
rows are inaccessible. Zero padding cannot contribute a decimal point to
the initial five-character format check. Both paths select the same
parser under the same units and supply identical sequences.

Each successful parse appends one value or component tuple to each axis.
Induction over the rows preserves order and length. Failed checks discard
both partial vectors. Neither output is published until the entire batch
succeeds. The scanner holds the GIL and keeps no reference to the text
after the scan. It checks ASCII before UTF-8 conversion and declines
Python NULs before padding could change their meaning.

For each axis the two boundary parses are unchanged. Each subsequent
normalizer invocation still receives precisely the same unit as its only
positional argument. Consuming all 3n − 2 one-element tuples with starmap
gives the same sequence of cache calls as the previous map. The count is
positive throughout the input range. This assumes an ordinary normalizer
that does not observe argument tuple identity. Derivation of the count
from the original Astropy path and final lexer agreement remain empirical.

This argument concerns the adapter change. The previous
[decimal arithmetic argument](../development323/PROOF.md) and
[sexagesimal analysis](../development220/PROOF.md) have separate
dependencies on the reference parser and floating-point rounding.
A decline passes the original arguments to Astropy. Its parser decides
whether to return a result, warn or raise an exception.

## Executable checks and remaining gaps

[prove.py](prove.py) checks all 528 possible row and batch widths with a
different symbolic token per position. Substitution of nonzero ASCII
values for tokens preserves the prefix and the set of positions inspected
for a dot. The script also compares the compiled parsers on 10,160
single-character substitutions in three representative strings. That
second check samples real program behavior.

The differential tests compare frame state, units, dtypes, shape, strides,
bytes, warnings, exception types, messages and causes, lexer position,
cache counters, binding restoration and input identity. They include
unsupported types, mixed lengths, signed zero, the poles, non-ASCII,
NULs, invalid rows at multiple offsets and size boundaries.

The [full ZTF replay](full.json) checked all 899,259 derived pairs, the
four angle digests and the complete output files. The [independent SDSS
replay](sdss-parity.json) checked the same four components and the full
latitude mask on 105,783 names. The [timed observations](REPORT.md) repeat
the digest comparisons. These checks rely on SHA-256 for byte comparisons
where the original buffers are unavailable.

No machine proof connects the model to compiled Rust or to every Astropy
state transition. Hidden parser state, arbitrary invalid input, other
runtimes, resource failures, floating-point flags and concurrent observation
remain open. Neither survey establishes how often astronomers use this code.
