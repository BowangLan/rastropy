# Behavioral contract and evidence

The reference is unmodified Astropy 7.2.4 with NumPy 2.5.5 on
little-endian CPython 3.12.16, Linux x86-64. A differential comparison
starts from equivalent fresh files, a clean field cache unless a test
specifies otherwise, the same options and the same caller actions.
The [adapter](../../../src/rastropy/_fits_text.py) owns conversion
temporaries. Astropy owns record creation, cache keys, scaling, scalar
access, memmap mode, headers, error reporting and file lifetime.

## Assumptions and supported domain

* Use standard Astropy FITS classes, stable files and lawful NumPy
  storage with correct shape, allocation and stride metadata. Inputs
  remain live. No other thread, process, signal handler or custom
  callback mutates the data, library bindings or options during a call.
  Allocations succeed. Floating-point parsing uses the standard
  rounding environment. Neither malicious array metadata nor memory
  exhaustion is covered.
* The context is entered on the main thread. Eligible helpers run in
  the active context from the expected Astropy caller with the native
  functions still installed. The three temporary bindings are process
  visible. A nested context reuses the active bindings. A worker thread
  and a separate empty context take the original path. The scope restores
  the bindings it still owns, including after an exception. Avoid other
  code that changes these private symbols or inspects frames while active.
* Fields must be exact one-dimensional character arrays with native
  storage, no dtype metadata, at least 4,096 rows and stride at least
  the field width in bytes. At most 2²⁶ characters per column. Decode
  admits ASCII octets 0 through 127 and widths from 1 through 4,096.
  A one-byte strided column may need a contiguous copy.
  For writeback the aligned C-contiguous Unicode input must have the
  same width and shape as the disjoint writable byte destination.
* Numeric fields require the stock ASCII column and format, an integer,
  string or absent null marker, the ordinary zero fill, width from 1
  through 128 matching the record, and at most 2²⁴ rows. Supported
  conversions are fitting decimal signed integers (i2, i4, i8) and
  finite binary64 conversions of ordinary decimal strings with optional
  exponent, including D. The parser accepts printable ASCII and space
  padding, with mapped null and empty tokens. Unsupported parsing,
  overflow, nonfinite results and control bytes cause reference
  conversion of the entire column. This does not guarantee that Astropy
  accepts a rejected column.
* Standard public results and exceptions are the contract. The local
  Table classes have their own class identities. Private helper identity
  inside the context, Python trace frames, exact warning source lines,
  allocator state, processor status flags, timing and memory use are
  outside the comparison.

## Arguments that can be checked directly

1. **Byte expansion.** For an admitted row index `i` and byte index `j`,
   Rust reads `start + i*stride + j` and writes code point `i*width + j`.
   The row stride is at least the width, the inner stride is one and
   the target has exactly `n*width` aligned words. The checked span,
   byte cap and disjoint buffers bound the read and write indices.
   The contiguous implementation enumerates the same order. Bitwise
   OR across a row is below 128 exactly when every byte is below 128.
   In that domain zero extension gives the ASCII code point, including
   NUL. Trimming terminal NULs and zero padding back to the declared
   width leaves the same words. Interior zeros and spaces survive.
2. **Width and ownership.** For width above one the maximum decoded
   length reaches the declared width exactly when some final byte is
   nonzero. Width one is the minimum decoded dtype. Under the observed
   NumPy width and Astropy cast rules, a full width returns a character
   array view of an owning ndarray. A narrower intermediate requires
   an owning character array. The adapter copies only in the latter
   case. The ownership rule depends on these library versions.
3. **Encoding.** The same high-bit predicate over unsigned words checks
   that narrowing loses no information. For ASCII, widening then
   narrowing is the identity on the fixed-width payload. A temporary
   owns every result until validation succeeds. A same-dtype copy
   writes the original row locations, preserving adjacent fields.
   Astropy then normalizes trailing blanks. If the check fails no
   destination byte has changed before the original iterator runs.
   Its exception and partial writes therefore start from the original
   input state.
4. **Numeric transformation.** On printable ASCII, boundary whitespace
   consists only of spaces. Trimming those and replacing D by E commute.
   Compare the result with the encoded, stripped and width-truncated
   `str(column.null)`. An empty or matching token converts to zero.
   Otherwise ordinary signed integer digits denote the same mathematical
   value under both decimal parsers when representable. The result is
   copied into an owning NumPy array, then original Astropy scaling
   continues. A rejected row discards the scratch vector. The binary64
   parser comparison is empirical. Correct rounding for every accepted
   token has yet to be established.

These are conditional arguments about isolated transformations. There
is no machine-checked equivalence proof of the Python, PyO3, NumPy and
FITS file pipeline. In particular the width inference, NumPy assignment,
reference null comparison, warning behavior and decimal conversion
depend on external implementation details.

## Observations

| Evidence | Checks and bounds |
| --- | --- |
| [151 FITS tests](../../../tests/test_fits_text.py) | 0, 1, 4,095, 4,096 and 4,097 rows, interleaved columns, NUL, blanks, high bytes, arbitrary byte examples, TDIM, dtypes, bases, flags, scalar and slice behavior, cache aliasing and edits |
| Same public tests | Errors and warning categories and text, invalid markers, scaling, signed zero, subnormals, late malformed fields, partial writes on non-ASCII input, stream position, headers, file bytes, readonly and update modes, explicit flush followed by another edit, getdata after close, Table and QTable, nested scope and restoration |
| [Additional boundaries](test_limits.py) | 12 passes on the measured wheel. Widths 4,095 through 4,097 and 127 through 129, total character and numeric row ceilings, checksum-bearing writes with only the timestamp fixed, independently verified CHECKSUM and DATASUM for both HDUs |
| [Finite input probes](stress.py) | 110,592 text rows, including every one-byte ASCII value and every ordered pair of ASCII bytes, random wider rows with and without final NULs, strided writeback and sentinel neighbors. 535,165 numeric rows, including every canonical decimal integer from −999 through 9,999, random i32/i64 and finite random binary64 values rendered with D exponents |
| [Complete suite](raw/complete.log) | 14,714 passed, 389 subtests passed, 11 warnings. The [497 focused tests](raw/focus.xml) and [960 qualification cases](raw/qualify.xml) overlap this suite. [170 Rust tests](raw/rust_final.log) passed. |
| [Selected Astropy FITS tests](raw/upstream2.log) | Same ordered test names with and without scope, 498 passed, 12 skipped, 2 deselected, 4 warnings per mode. Eight skips concern non-mixin inputs, three require objgraph and one requires PIL. The initial unscreened baseline stopped with status 137 near the large-memory cases. The cause was not independently diagnosed. The final command excludes hugemem and remote data for both modes. |
| [Input reconstruction](oracle.py) | All nine fingerprint sets reconstructed from raw file bytes, independent of Astropy's field converter. The three edited file lengths and digests agree. No digest equality is an unconditional proof of equal contents. |
| [Complete SDSS Table and QTable](raw/sdss-table.jsonl) | On 546,856 rows, all 23 columns matched for stored values, masks, types, units, flags, strides, descriptions, format and table metadata. Each case used one Rust conversion. With the always filter each side emitted 21 UnitsWarning messages. QTable also emitted two AstropyUserWarning messages. Categories, texts and ordering matched. |
| [Audit tests](test_verify.py) | 57 passes including altered timing order, clocks, shapes, flags, storage, field and file digests, control calls, dispatch and environment identities. |

The [fingerprint model](raw/oracle.json) uses fixed offsets for six
exact input hashes. It uses Python integer and float conversion and
NumPy unsigned widening. It models persisted spaces separately from
the cached Unicode arrays. It first assumed the SDSS primary HDU ended
after one block. The original contains XML data, placing the first
extension at byte 8,640. After that correction the original SDSS
update still disagreed. A [reference-only trace](raw/trace.log)
showed that EXTEND moved before VOTMETA at offsets 320 and 400. The
corrected reconstruction explicitly requires and swaps those two cards.
See [initial attempt](initial-oracle.py.txt), [initial failure](raw/oracle.log),
[second comparison](raw/oracle2.log) and [final comparison](raw/oracle3.log).
This correction used information from the reference output. It leaves
the timing journals unchanged and limits independence of the header check.

## Development failures and remaining gaps

The [first comparison](raw/first.log) revealed a real one-byte stride
problem. A reshape could expose the record stride on the singleton axis.
The adapter now canonicalizes that case. The same run exposed incorrect
test expectations about I10 and the number of accessed fields. A
[second test](raw/second.log) needed i2 support for a narrow integer
field. The [third run](raw/third.log) corrected expectations about a
rejected overlong null definition and the two getdata field accesses.
The [fourth run](raw/fourth.log) passed. Clippy also rejected an alignment
API newer than the crate's stated Rust minimum. The final code checks
the address modulo the required alignment.

An [initial SDSS observation](raw/sdss-table-first.log) used a Column
attribute on a Quantity. The [corrected observer](sdss_table.py) uses
the shared `info.description` interface. The audit also distinguishes
the two extra QTable warnings from the unit parsing warnings.

An exhaustive comparison over all layouts, HDU compositions, thread
interleavings, decimal spellings, memory-mapped file failures, custom
subclasses, external hooks, alternative library versions and platform
rounding modes remains open. The selected upstream suite contains
small inputs that can entirely delegate. It establishes compatibility
of those observations, without implying native dispatch for each test.
The [Fermi probe](raw/fermi.jsonl) demonstrates this distinction on a
public dependency.
