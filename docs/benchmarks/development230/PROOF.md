# What the ECSV checks establish

The comparison is with Astropy 7.2.4, NumPy 2.5.5 and the public write
API, on the [domain in the user guide](../../ecsv.md). The tests check
observable output and selected state. There is no machine-checked proof
that the two programs are equivalent across this domain.

## Structural arguments

1. **Position in the call chain.** Astropy chooses the output format,
   constructs its temporary table, serializes mixins, selects columns
   and creates the header. The [adapter](../../../src/rastropy/table/_ecsv.py)
   handles only the body on the path through the original
   [ASCII UI](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/ascii/ui.py)
   and the reference reader’s write method. It checks the two code objects,
   data class, splitter settings and relevant bindings. Direct calls on
   retained low-level writers still run the base method. They expose
   per-row strings, column attributes and splitter state to the caller.
2. **Join identity.** Let H be the rows of an already constructed header,
   R the nonempty sequence of data rows and L an LF. Joining H followed
   by R with L produces the same string as joining H followed by a single
   element containing the L-joined R. This follows by expanding the
   definition of join, including empty fields and embedded newlines.
   Astropy still owns the final newline and actual stream writes.
   This argument is exact conditional on equality of each row and the
   temporary list being private.
3. **Range and storage.** For n rows of element width w, checked
   multiplication requires exactly n·w bytes and each mask requires n
   bytes. For 0 ≤ i < n, the half-open interval [i·w, (i+1)·w) lies
   within that slice. Rust reads byte slices using little-endian
   conversions. The [encoder](../../../rust/src/ecsv.rs) uses no typed
   pointer cast or unsafe block. Python packs non-contiguous views and
   byte swaps non-native data first. Column order is the prepared
   list order and the outer loop advances one row at a time. A declined
   field discards the private string before appending any body text.
4. **Bounds.** Signed and unsigned integers need at most 20 characters.
   Boolean words need five. Binary64 scientific text fits in 25
   characters including sign, decimal point and exponent. A byte cell
   uses at most twice its width plus two quotes. A Unicode position
   requires at most four UTF-8 bytes, including the case of a doubled
   ASCII quote. Reserve one more byte per cell for a separator or LF.
   Both sides bound the sum times n before encoding. The bound limits
   encoded length. Allocator slack, array copies, Python text, header
   and destination can increase peak memory.
5. **Context restoration.** Activation stores a context token and
   installs a class attribute only when the original method is inherited.
   A nested scope reuses the owner. A finally block resets the token and
   removes the attribute only if its value is still this wrapper. This
   recovers the original lookup in the absence of concurrent changes.
   During activation another thread may observe the wrapper. The
   dispatch checks both the main thread and the active owner.

## Field-level obligations

The reference [ECSV scalar loop](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/ascii/ecsv.py#L447-L486)
converts a scalar to a string and replaces masked values with empty
fields. Serialized mask columns in the alternate convention are ordinary
Boolean fields at this point. Integer rendering assumes the usual
base-ten semantics of itoa. Bytes are accepted only when ASCII. Unicode
uses valid scalar values. Trailing zero padding is removed before trimming
spaces and tabs. For the default dialect, duplicate embedded quotes and
quote any field containing the delimiter, a quote, CR or LF. The space
dialect and single-field rows quote an empty value. The reference’s
internal sentinel can change other cells in the same row, so its presence
in a field causes delegation. These arguments depend on the pinned CSV
and scalar behavior.

The float path takes the shortest digits from
[Ryū](https://docs.rs/ryu/1.0.23/ryu/struct.Buffer.html) at the original
precision. It applies [NumPy’s scalar notation rule](https://github.com/numpy/numpy/blob/v2.5.5/numpy/_core/src/multiarray/scalartypes.c.src#L1321-L1368)
to the binary value. The nonzero positional ranges start at 0.0001 and
end just below 10⁶ for binary32 or 10¹⁶ for binary64. The binary32
representation of 0.0001 lies below the lower limit. Rust’s binary64
threshold is the first binary64 value at or above that decimal limit,
so there is no representable binary32 or binary64 value in between.
Scientific rendering uses an explicit exponent sign and at least two
exponent digits. Negative zero, infinities and quiet NaNs have dedicated
cases. Signaling NaNs that reach float formatting decline. Equality
of all shortest-decimal tie choices and all ambient floating-point
behaviors remains unproved.

## Empirical checks

* [Focused tests](../../../tests/test_ecsv.py) check return values,
  complete stream arguments, positions, file refusal and overwrite,
  failures on either write, exception types and messages, warnings,
  original column identities and metadata, flags, raw data and masks,
  thread and context isolation, nested scopes and exceptional exits.
  They include endian and stride variants, limits, non-finite inputs,
  mixins, masks, quotes, malformed buffers, a randomized bit test,
  unsupported inputs and explicit dispatch assertions.
* [Integer and string enumeration](exhaust.py) traversed every 8-bit and
  16-bit signed and unsigned value and both Boolean values. For both
  delimiters it tested all 7,381 words of lengths zero through four
  over nine characters as both byte and Unicode columns, with a second
  reversed and partly masked column. This establishes those finite
  comparisons for the tested construction only.
* [Float comparisons](float_stress.py) matched 2,614,804 fields against
  NumPy scalar strings. They include every finite binary16 pattern
  promoted to each precision, random finite bit patterns, neighborhoods
  of notation changes, signed zero and powers of two. Some values repeat.
* [Upstream tests](upstream.sh) passed the same 1,010 ECSV cases outside
  and inside the scope. Small fixtures exercise delegation. The
  [preflight and timing driver](../../../benchmarks/ecsv.py) checks actual
  Rust dispatch separately. The [file round trip](roundtrip.py) checks
  every valid measurement bit, masks, dtypes, units, class and complete
  readback state as recorded by the driver. Default empty cells lose the
  underlying masked value. [Explicit mask columns](data_mask.py) retain
  those bytes for these data.
* [Evidence checks](verify.py) compare the saved observations with
  frozen release inputs, raw array bytes, output digests, runtime
  identities, whole schedules and control intervals. [Negative
  cases](test_verify.py) corrupt each type of evidence. Recomputed
  digests assume SHA-256 collision resistance and a trusted manifest.
  There is no external signature or independent timestamp.

## Limits

Assume stable inputs, ordinary NumPy arrays with valid backing storage,
standard scalar formatting, normal floating-point mode, an unmodified
Astropy and interpreter, and enough memory. Arbitrary user callbacks,
audit hooks on frame access, private implementation details, method
introspection during the scope, low-level floating-point flags, signals,
concurrent writes or class changes and allocation failures are outside
the argument. No guarantee covers crash recovery or durable file-system
writes. The adapter keeps the GIL during native encoding. Wrapper frames
can change tracebacks and warning locations. The local Table subclass
differs from the original by identity. Secondary Astropy 8.0.3 comparisons
cover three catalog byte strings only. The wheel depends on Astropy 7.

## Release validation

The [complete installed-wheel run](raw/complete.log) passed 14,395
tests and 389 subtests with 11 warnings. The warnings include optional
Lightkurve functionality, redshift ordering, invalid arithmetic and a
zero time-bin size in a failure test. Both ambient-state cases passed
in this run. The [prior x87 history discrepancy](../development229/PROOF.md)
remains relevant on this host. A clean run cannot prove it is resolved.

The [focused run](raw/focus.log) passed 107 ECSV tests and 146 native
buffer tests. The [Rust suite](raw/rust.log) passed 164 tests. The
[staged run](raw/qualify.log) passed 960 tests for the separate MAD
binary admission change. These suites overlap. The [30 audit tests](raw/negative.log)
also passed. The [source distribution rebuild](raw/rebuild.json)
matched all 59 package payloads including the native library. This
comparison excludes wheel container metadata.
