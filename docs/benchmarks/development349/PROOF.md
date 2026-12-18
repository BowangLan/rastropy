# When may the FITS reader omit a mask?

## Observable contract

The reference is Astropy 7.2.4. Inside
`rastropy.accelerate_fits_tables()`, existing Astropy imports still
resolve to their original Table class. The scope wraps the FITS
connector's recursive reader and private writer helper. It restores
only the bindings it still owns. It runs on the main thread, checks
context ownership and respects the reference backend and environment
disable switch. The reader admits NumPy 2.4.6 and 2.5.5. The writer
also requires a little-endian host.

The [reader guard](../../../src/rastropy/_fits_valid.py) considers a
local file or standard memory stream during Astropy's internal
HDUList call. There must be one primary HDU and one ordinary binary
table. The HDU request must be implicit or explicitly 1, with byte
strings, masking enabled, no whitespace stripping, native mixin
conversion, fsspec or memory mapping. Require at least 4,096 rows,
at most 512 MiB of consecutive packed records, 1–256 fields of
1–4,096 bytes each, and an empty conversion cache. Reject heap data,
TNULL, scaling, explicit dimensions, unrecognized types and padding
between fields. The dtype must match the exact field offsets, repeat
counts, names and byte orders. Supported TFORM codes are B, I, J, K,
E, D, C, M and A. A table containing only integers takes the ordinary
path.

## Conditional argument

In [Astropy's reader](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/connect.py#L291-L346),
masking affects a column when it has a declared null value or at least
one float or complex NaN or an empty string. The
[Rust scan](../../../rust/src/fits_valid.rs) is sufficient to establish
that none of those conditions hold on an admitted record buffer.

1. With no TNULL, integer fields require no mask. Integer values
   themselves cannot cause a mask in this branch.
2. Every numeric real component is stored big-endian. Bits 14 through
   7 of the high word of binary32 or bits 14 through 4 of binary64
   contain the complete exponent. Testing those bits rejects every
   NaN, including signaling NaNs. It also rejects infinities, which
   Astropy may keep unmasked. The same argument applies separately to
   each component of a complex field and every entry of a vector.
3. A text field whose first byte is 33–126 cannot be empty after
   ignoring trailing NULs and ASCII whitespace. A leading space or an
   empty field causes a conservative fallback.
4. The validated widths sum to the stride. Every tile starts at a row
   boundary. In a tile of R records, field offset o in row i is at
   i times the stride plus o. Stepping by one stride from o visits
   every first byte once. The last, shorter shifted chunk still
   contains the whole field. The numeric loop advances by exactly
   one component width. Every rejecting branch hands the same
   loaded records back to Astropy without changing any bytes.
5. On acceptance every mask test would be false. Passing
   `mask_invalid=False` to the original reader creates the same
   Column objects with the same data backing, units and metadata.
   Astropy always handles the actual file, index selection, parsing,
   warnings and any masked result. An all-missing field or even one
   NaN sends the whole table through the reference masking logic.

This relies on standard Astropy and NumPy classes and conversion
behavior, valid FITS storage for the admitted layout, stable memory,
enough resources and no concurrent modification, foreign hooks or
reentrant mutations between inspection and reading. The scope and
wrapper frames are visible to reflection. Exception traceback identity,
floating-point status flags and behavior under memory pressure are not
covered by this argument.

## Writer lifetime

The [private writer](../../../src/rastropy/_fits_pack.py) retains the
[packing contract and byte proof](../development346/PROOF.md).
Astropy constructs a second FITS_rec view for the HDU. Both normally
share a set of weak references to all fields. Astropy's
[destructor](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/fitsrec.py#L623-L666)
removes its column definitions and copies fields that still have
references. The base record still owns every definition when the
temporary view is released. Thus the view would copy even columns
that die immediately with the base.

Only when the HDU holds a direct view, the definitions and weak set
are shared, and each column points to the base record, give the
temporary view its own empty weak set. Its base remains alive through
the view's reference. The parent retains its ordinary destructor and
the original weak set, so it can preserve any surviving column when
its own definitions are released. This optimization changes no
record bytes and is confined to private output. No caller-supplied
HDU or result of the public table_to_hdu conversion uses it.
It assumes standard reference and weak-reference behavior and does
not cover external retention of private objects through inspection.

## What has been checked

* [Eight Z3 checks](prove.py) establish the bit predicates, witness
  alphabet and addressing facts above. They do not prove the compiler,
  NumPy, Python lifetimes, the file format implementation or the whole
  library. Rust unit tests independently enumerate all 65,536 high
  words for each width and exercise unaligned vectors across tiles.
* [Reader and lifetime tests](../../../tests/test_fits_valid.py)
  compare output bytes and masks, classes, strides, flags, units,
  metadata, later mutations and indexing, warnings, stream positions
  and failure classes and arguments. They include incomplete records,
  missing padding, multiple HDUs, custom settings, complex vectors,
  null integers, rejected schemas and retained private columns.
  [File and stream tests](../../../tests/test_fits_pack.py) cover
  overwrite failures, special float bits, formatting and indexed tables.
* [Astropy's connection tests](../development346/upstream.py) yielded
  the same 173 passes and eight skips with both settings on Python
  3.12. The dispatch counter was empty. These are compatibility checks
  for the wrapper and fallback. The dedicated inputs exercise Rust.
* Across 171 [survey reads](SURVEY-RESULTS.md), every field hash
  agreed with the bytes at independently specified FITS offsets.
  Observations include the original DR12Q vector fields and warnings.
  The [catalog verifier](report.py) separately checks indexed
  selection and FITS bytes against older stock observations and
  the [independent record oracle](../development346/oracle.py).

Only these observations and conditional arguments are claimed.
No test exhausts all valid headers, corrupt inputs or subsequent table
operations. The comparisons give no estimate of workflow prevalence.

## Local import path

The timed calls use the original Astropy Table with an explicit
scope. In the [local reader](../../../src/rastropy/table/_fixed_width.py)
the same guard runs during FITS reads with either explicit or inferred
format. Astropy still performs its normal conversion to the requested
subclass. The [local writer](../../../src/rastropy/table/_ecsv.py)
also enters the packing scope. The additional class admitted by the
packer is the exact Rastropy Table, with the reference length, mask
properties and array conversion methods. Local QTable, arbitrary
subclasses and overridden array conversion keep Astropy's writer.

The [import tests](../../../tests/test_fits_valid.py) compare explicit
and inferred reads and writes, overwrite refusal, post-read edits,
a newly masked field, retained class identity, worker isolation and
the reference backend. These tests compare class identities against
the requested class in each case. They check input state and output
bytes independently of the timed study. No separate speedup estimate
is claimed for the automatic import path.

[Six real-file comparisons](imports.json) ran the two local classes on
the three study 232 inputs. The [replay](imports.py) checks field
values, units, shapes, strides, flags, metadata, warning categories
and messages, output bytes and method restoration. All six read
checks ran in Rust. Only the local Table writes on the SDSS subset
and ZTF files used the packer. Each output matched its corresponding
Astropy class. Writes of the two different classes need not produce
identical files.

In the original DR12Q file, Astropy QTable promotes 12 integer fields
with units to float64 quantities. The replay derives their expected
bytes from the big-endian source integers by conversion to binary64.
This checks fidelity to the reference, which can itself lose precision
for large integer bit fields. Use Table for exact integer storage.

After [preparing the input files](SURVEY.md), rerun with the same
locked environment and `PYTHONPATH`.

```bash
study=docs/benchmarks/development349
uv run --locked --no-sync python -B "$study/imports.py" "$inputs" | cmp - "$study/imports.json"
```
