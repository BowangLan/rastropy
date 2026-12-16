# What is equivalent for packed FITS fields

The comparison is against [Astropy 7.2.4's byte converters](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/column.py#L2159-L2216)
as called by [FITS_rec](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/fitsrec.py).
The [scope](../../../src/rastropy/_fits_bits.py) substitutes the
[Rust kernel](../../../rust/src/fits_bits.rs) at initial field access,
column construction and writeback. The [input contract](../../fits-bits.md)
covers ordinary valid arrays, Astropy 7.2.4 and NumPy 2.4.6 or 2.5.5.
The recorded Fermi runs use 2.5.5.

## Byte-level argument

Let a row have `w` logical values, `m = (w + 7) // 8` stored bytes
and row stride `s >= m`. Each logical index `k` maps to exactly one
byte `k // 8` and lane `i = k % 8`. For a stored byte `x`, assigning
`x & (128 >> i)` into a Boolean output gives the truth value of bit
`7 - i`. The lookup table contains `(x >> (7 - i)) & 1` in that lane.
Reading a partial final byte copies just the required prefix.

For packing, a reduction by bitwise OR is at most one exactly when
every input byte is zero or one. Rust checks the entire source before
writing. This includes checking the representation of Boolean arrays
via a byte view. For a block of `n` canonical values, `1 <= n <= 8`,
Astropy starts at zero, shifts in each value by addition and finishes
by shifting left by `8 - n`. Induction gives the output
`sum(b[i] * 2**(7-i) for i in range(n))`. The set bits are disjoint,
so OR produces the same result for the final short block.

For a complete block Rust reads a little-endian word
`sum(b[i] * 2**(8*i))` and multiplies it modulo `2**64` by
`0x8040201008040201 = sum(2**(9*j) for j in range(8))`.
Positions `8*i + 9*j` are distinct. A collision requires the
difference in the two i indices to be a multiple of nine, which forces
both indices to match within their ranges. No carries occur. Positions
56 through 63 require `i + j = 7` and equal `63 - i`. The high byte
therefore gives exactly the same result. Higher products wrap away.

Consequently unpacking a packed logical row recovers all values.
Packing a freshly expanded raw row preserves every used bit and clears
the unused low bits. **Reading alone leaves those padding bits intact.**
The logical buffer is contiguous. Stored bytes at offsets
`r*s + j` with `0 <= j < m` lie inside the checked span
`(rows - 1)*s + m`. Different rows occupy disjoint intervals.
Positive strides, exact shapes, checked endpoints and disjoint buffers
keep writes away from source bytes, gaps and neighboring fields.

[prove.py](prove.py) checks 39 local implications with Z3. They include
the bit-vector equalities, the last byte projection for every tail,
integer bounds and the two mission flag tests. The solver operates on
a model written separately from Rust. The translation of the loops,
NumPy assignment behavior, PyO3 borrowing, guards, compiler and machine
remain assumptions. Rust unit tests exercise all 256 bytes at each
final width and one pattern with sentinels at every width through 4096.

## State, errors and empirical checks

Astropy creates and caches the output array and owns the record, field
references and file. The kernel fills its destination and returns control
to the same caller. Applying the byte result at successive calls assumes
no intermediate observer during conversion. Repeated reads use the same
cached object. Editing it affects later writeback. Restoring bindings
does not revert file writes. The caller and storage guards delegate
unsupported cases before mutation. In particular, a declined packing
call must leave Astropy free to perform any partial writes before an error.

* [Differential tests](../../../tests/test_fits_bits.py) check cache identity,
  aliases, edits, repeated writes, update and close, memory layout, strides,
  padding, generated inputs, dispatch, exception unwinding and thread
  isolation. They compare warning categories and messages, exception
  types and arguments, and the resulting bytes for rejected layouts,
  including read-only records, short fields and wrong dtypes.
* [Example tests](../../../tests/test_fermi_flags.py) compare physical
  big-endian rows for populated and empty selections and repeat an
  attempted write to an existing path. The [observational checks](../../../benchmarks/fermi_flags.py)
  use fixed offsets and integer masks on the mission file. Independent
  decoding covers six fields. The other 17 columns use Astropy as oracle.
  SHA-256 checks assume collision resistance.
* [limits.py](limits.py) compares complete reference and scoped arrays
  and checks edited bytes with NumPy in chunks of 65,536 rows. At
  16,777,216 rows widths 15 and 16 use Rust. Width 17 crosses the
  logical size limit. At 16,777,217 rows width 8 crosses only the row
  limit. Both declined cases ran through Astropy. See [results](limits.json).
* [upstream.py](upstream.py) ran eight installed FITS test modules in
  separate [stock](stock.json) and [scoped](scoped.json) interpreters.
  Each passed 542 and skipped 11 with matching ordered outcome hashes
  and four collection warnings about unknown marks. Three skips lacked
  objgraph and eight involved inapplicable mixins. The scoped runs sent
  10 unpack and 9 pack calls to Rust and 9 unpack and 15 pack calls to
  Astropy. With objgraph 3.6.2 both [stock](objgraph-stock.json) and
  [scoped](objgraph-scoped.json) passed 545 and skipped eight, with
  two more native unpack calls. Two `hugemem` tests of multi-GiB
  variable-length heaps were
  deselected. Earlier attempts including those tests stopped without a
  final status in either arm. The cause of these local interruptions
  remains unknown. The Linux CI job runs the P and Q heap tests
  separately and requires two passes with zero bit conversions per arm.

## Open limits

The tests sample the Python integration. They do not establish universal
equivalence of the library. Assume unchanged dependencies, stable valid
buffer lifetimes, synchronous main-thread use, successful allocations
and no concurrent mutations. Separate virtual mappings of the same
storage, invalid strided views, asynchronous exceptions, audit hooks,
traceback frames, hidden runtime state and inspection of temporary
bindings are outside the argument. Memory use, timing and instrumentation
can differ. The [measurements](REPORT.md) cover one week on Linux,
with warm local files. They cannot establish population coverage.
