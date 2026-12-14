# Indexed catalog reader contract

These arguments concern [the local descriptor](../../../src/rastropy/table/_fixed_width.py),
[the Rust input index](../../../rust/src/fixed_width/source.rs) and
[column conversion](../../../rust/src/fixed_width.rs). They extend the
[previous arguments for field slicing, name projection, conversion and masks](../development217/PROOF.md).
The oracle is Astropy 7.2.4 with NumPy 2.5.5. See its
[input and output classes](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/ascii/core.py),
[fixed-width readers](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/ascii/fixedwidth.py)
and [guessing code](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/ascii/ui.py).

## Conditions

The indexed path requires the default registry and ordinary fixed-width formats
with no custom header position, comment rule, reader, fill rule or converters.
It assumes standard class attributes, no concurrent or reentrant changes,
stable regular files, standard codecs and adequate memory. See the
[entry checks and resource bounds](../../table.md#reading-fixed-width-catalogs).
An explicit format is required even when guessing is enabled. Typed CDS and
MRT readers can use the splitter alone. They retain Astropy's conversions.

## Arguments by inspection

1. **Bounded decode.** Immutable Python bytes stay live across the synchronous
   native call. Each call owns a fresh decoder, a disjoint initialized output
   vector and separate consumed and written lengths. The native handle is
   released once after the call. The untrusted little-endian trailer size
   must be at least one byte, at most 256 MiB and at most 256 times the
   input length. Only FTEXT, FNAME and FCOMMENT flags are allowed. Under the
   [libdeflate contract](https://github.com/ebiggers/libdeflate/blob/master/libdeflate.h),
   success checks the data checksum and length, and the consumed length
   identifies one member. Requiring the exact input and output lengths
   excludes a suffix, a second member and a truncated result. For a valid
   admitted stream, equality to the original bytes follows conditionally on
   both decoders implementing gzip correctly. CRC32 alone cannot prove that
   two byte sequences are identical. A declined decode returns no data to
   the splitter and Astropy decides the public result.
2. **Line selection.** For admitted ASCII, LF and CRLF have the same boundaries
   in Rust and Python. The scan rejects any remaining bytes 11–13 or 28–30.
   Of Python's ASCII whitespace only tab, 31 and space remain. Skipping lines
   consisting entirely of those characters and recognizing a leading hash
   after them therefore implements the upstream blank and comment filters.
   Initially the index is zero. A blank or comment leaves it unchanged.
   Each other line increments it once after testing membership in the
   half-open data slice. By induction the recorded intervals select exactly
   the ordered data rows of that slice. Start and stop are nonnegative, start
   at most 4,096 and stop absent or below 2³¹. A source of at most 256 MiB
   has all offsets representable by the stored 32-bit integers.
3. **Header and metadata.** The preview contains every comment in order, even
   after the data slice, and a prefix through the first selected row and the
   first two noncomment rows. This covers the header, position line or first
   data row used for these standard formats. The preview is sufficient for
   those header observations. The data splitter sees the independently indexed
   full slice. If it declines projection, the adapter materializes all selected
   data lines. No reader may infer the table length from the preview. Custom
   readers that could observe this shortcut are outside the argument.
4. **Conversion.** For 2–16 retained fields and at least 4,096 rows a tentative
   pass infers integer or decimal type from each first token. If every later
   token succeeds with that type, the sequence of conversions for each column
   equals that of the original per-column Rust routine. A decimal first token
   already forces every token through decimal parsing there. A later change,
   blank, overflow or unsupported token discards the tentative vectors and
   restarts the per-column routine at row zero. This preserves an earlier
   negative zero on promotion and lets upstream handle a failed column.
   No partial vectors are installed on this decline. This is a conditional
   equivalence between two Rust paths. Uniform agreement between the Rust and
   NumPy decimal converters remains open.
5. **Lifetime.** A frozen source owns its decoded string or a strong reference
   to an exact Python string. The index stores offsets, never pointers to
   mutable input. No parse cache outlives the call. The descriptor drops its
   reference in a finally block and removes its own hook keywords from the
   public trace. Registry and class attributes are left intact.

## What was tested

[Reader tests](../../../tests/test_fixed_width.py) compare column order,
classes, data and mask bytes including hidden cells, dtype, strides, ownership,
writeability, fill values, metadata, warnings, completed traces, errors and
independence after mutation. [Randomized trials](differential.py) compare 1,000
inputs in two backend modes. [Compressed trials](compressed.py) compare 960
more in the same two modes. Of these 240 took the gzip path, 320 declined and
returned tables, and 400 declined and raised the observed reference exceptions.
The trials include data boundaries, LF and CRLF, optional names and comments,
UTF-8, multiple members, padding, truncation, corruption and trailing bytes.
The successful native cases also compare the selected lines to Python's
gzip decode. [Independent survey checks](crosscheck.py) read every dictionary
field and the final string mask. The [audit](verify.py) checks all retained
arrays, call identities and paired schedules. These are finite empirical checks.

### Independent search check

The [declination sweep](angular.py) uses the inequality that great-circle
distance is at least absolute latitude difference. In the haversine formula
the longitude contribution is nonnegative on the admitted latitude range.
Thus, in real arithmetic, a block's latitude range extended by the maximum
block radius plus one arcsecond contains all possible neighbors and any pair
within one arcsecond of its cutoff. This bound holds across the RA seam
and at both poles. The sweep evaluates all ordered candidates inside that
band. It does no tree traversal and sorts pairs lexicographically for the
membership comparison only. The public API comparison still requires the
original ordered outputs.

The minimum observed distance from a cutoff was 0.01184187 arcseconds.
The largest permitted radius perturbation was 1.561 × 10⁻⁸ arcseconds
rounded up. The largest observed discrepancy between the two distance
computations on returned pairs was 5.37 × 10⁻¹¹ arcseconds. This margin
supports the empirical membership result. It does not bound every
floating-point operation on all rejected pairs.

## Outstanding obligations

* Exact class identity differs for local subclasses. File-open counts, private
  reader objects, concurrent trace inspection and timing fields can differ.
  A declined probe can open a local file twice. The metadata check cannot
  detect every same-size concurrent rewrite.
* No uniform proof covers malformed deflate bitstreams, all header and guessing
  failures, custom plugins, every decimal rounding case, memory exhaustion,
  CPU flags or other environments. The size limits constrain native steps,
  not the fallback reader's memory consumption.
* Cosmological apertures use relative tolerance 2 × 10⁻¹¹ and absolute
  tolerance zero. Membership, ordering and final separations are checked
  exactly on this dataset. A pair on an arbitrary radius boundary can change
  membership within that tolerance.
* Shared objects use the original Astropy implementation. The [project call
  tests](test_direct_calls.py) sample particular inputs and effects. They
  neither establish complete behavior of those APIs nor qualify any project
  for the workflow target.
