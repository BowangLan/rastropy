# What the ECSV checks establish

The reference is the installed Astropy 7.2.4 ASCII ECSV reader on CPython
3.12.16, NumPy 2.5.5 and Linux x86-64. The primary operation is
`Table.read(path, format="ascii.ecsv")` using the original class. The
[adapter](../../../src/rastropy/table/_ecsv_read.py) wraps the inherited
reader for the active context. Its [Rust decoder](../../../rust/src/ecsv_read.rs)
receives the text already acquired by Astropy. The [writer obligations](../development230/PROOF.md)
apply independently to the write side of each round trip.

## Contract and assumptions

* Assume the ordinary installed readers, CPython CSV implementation and
  NumPy scalar converters. The guard checks versions, class and method
  bindings, splitter options, default empty-field replacement and the
  floating-point rounding mode. It assumes ordinary method lookup,
  unmodified libraries and an unchanging execution environment. See
  [size and type limits](../../ecsv.md#supported-reads).
* Assume round-to-nearest ties-to-even, IEEE binary32 and binary64,
  gradual underflow, normal exception handling, adequate memory and no
  concurrent mutation or asynchronous interruption. The stress comparison
  uses NumPy's conversion of lists of strings. For decimal input to a
  binary32 column the assumed reference first converts to binary64.
* The supported observation includes public class, column order, values
  and hidden values, data types, masks, units, metadata, stream position,
  warnings, errors and restoration of method bindings. The local
  `rastropy.table.Table` and `QTable` are subclasses. Use scoped original
  imports for class identity. Wall-clock values in a read trace vary.
* The original public UI still owns file handling, registry selection,
  Unicode decoding, header and YAML processing, column names, projection,
  table construction and mixin reconstruction. String fields still pass
  through upstream mask and dtype inference. Rust supplies typed arrays
  for eligible numeric fields. The context restores its own class methods
  on exit. Direct reads on retained low-level instances use Astropy.

## Bounded deductions

These are local arguments under the assumptions above. There is no
machine-checked equivalence proof of the combined Python and Rust program.

1. **Row order and atomic rejection.** The compact scanner begins at the
   first data byte. For every completed row it has appended one value
   per schema column, checked every field boundary and consumed the final
   LF. A row extends that invariant only after all its checks. Termination
   requires the cursor to reach the end of the body. The general scanner
   skips blank and comment lines and requires exactly one field per
   declared column on each other line. An incomplete result stays in
   local vectors. Compact rejection discards those vectors before a
   general attempt. General rejection supplies no columns. Astropy then
   receives every original data line from the same decoded string.
2. **Integers and short decimals.** A validated 18-digit magnitude is at
   most 10¹⁸ − 1, less than 2⁶³. Destination conversion checks the
   declared width and sign. An overlong scan can wrap internally but
   fails validation before that value can be accepted. A compact fixed
   decimal uses at most 15 digits total. Both the significand and its
   power-of-ten denominator are integers no larger than 10¹⁵, below
   2⁵³. Conversion to binary64 is exact for those operands. Correctly
   rounded division gives the nearest binary64 value of their quotient.
   Applying the sign preserves negative zero. Any binary32 cast follows
   that division, including the possible double rounding of the reference.
   This argument does not establish the full decimal parsers' equivalence.
3. **Empty numeric fields.** With default all-column replacement,
   an empty numeric field contributes the value zero and a true mask bit.
   At the first missing field the mask is prefixed with one false bit for
   each prior row. Subsequent rows append exactly their missingness bit.
   An entirely present column has no mask allocation. Blanks that could
   interact with projection or custom fill selection cause delegation.
   A conventional ECSV empty field has already lost any original hidden
   value. The benchmark requires zero on readback and verifies the source
   still holds the original bits. The separate `data_mask` representation
   preserves those bits in the file.

## What was tested

[Public differential tests](../../../tests/test_ecsv_read.py) compare the
reference with the scoped original and local classes. They cover both
delimiters, line endings, mixed quoting, sparse masks, boundaries around
4,096 rows, signed zero, infinities, NaNs, integer limits, metadata,
Time and SkyCoord reconstruction, streams, aliases, custom splitters,
nested scopes, inactive contexts, worker threads and restoration on error.
The checks compare exception types and messages and warning categories
and messages. A bad final row tests rejection after a long valid prefix.
The tests explicitly preserve the projected-mask failure, filename probe
with an embedded NUL and the registry's handling of gzip suffixes.

[Post-read tests](test_transitions.py) compare Table and QTable after
view writes, independent copies, mask edits, metadata mutation, renaming,
reverse sorting, index addition and removal, failed indexed lookup,
row removal and insertion, pickle restoration and a further upstream
`data_mask` serialization and read. These four checks are separate from
the frozen project suite.

[Numeric and quoted-field checks](stress.py) tested 2,240,317 admitted
numeric tokens in two layouts. They include every 8- and 16-bit integer,
sampled wide integers, all finite binary16 values promoted to each float
width, random finite bit patterns and 12,288 decimal strings at and near
binary32 midpoints. Batches containing 2,014 additional fields outside the
binary32 guard declined. That count measures native rejection. It gives
no per-token evidence about the downstream warning path. All 7,381
strings of length zero through four over the specified nine symbols
were tested as quoted fields for both delimiters. These are exhaustive
finite subsets only.

## Open obligations

* General Rust float parsing, NumPy's parser, signed NaN representations
  and overflow or underflow signaling have only empirical cross-checks.
  Full equivalence for every accepted decimal spelling remains open.
* CSV quoting, Unicode whitespace, unusual valid headers and arbitrary
  combinations of serialized mixins have finite tests. The upstream suite
  includes paths that delegate. A passing upstream test need not enter Rust.
* The transient wrappers, internal row lists, private stack frames,
  object addresses, allocation histories, tracebacks, exact timing and
  hardware floating-point status flags can differ. Method inspection,
  tracing and audit hooks, third-party patches, signal handlers and
  suspending a scope across unrelated tasks are outside the guarantee.
* Independent array hashes and the offline checker detect inconsistent
  observations given trusted manifests. They do not prove execution
  provenance against an adversary. Test results and benchmarks apply to
  this build. They imply no prevalence or whole-project speed claim.
