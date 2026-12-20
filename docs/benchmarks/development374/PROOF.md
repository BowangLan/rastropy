# What changes inside an open FITS file?

Astropy 7.2.4 still opens and closes the file, owns its list of header/data
units (HDUs), manages its mapping and reads and scales the pixels.
[The opt-in scope](../../../src/rastropy/_fits_open.py) changes how a single
image HDU starts life and how its header is first decoded. An earlier
`from astropy.io.fits import open` still calls the same public function.

## Assumptions and boundary

* Use an unmodified Astropy installation, ordinary little-endian Linux
  CPython with the GIL and the release extension. The checked combinations
  are 3.11 with NumPy 2.4.6 and 3.12 or 3.13 with NumPy 2.5.5. The
  [common checks](../../../src/rastropy/_fits_getheader.py) cover package
  sources, class and function identities and FITS configuration. Expect
  defaults, no custom HDU registry, an active main-thread context and
  unchanged reader internals. Only the two installed bindings are restored
  and only while still owned by this scope.
* Astropy has a regular local `.fits` file open in `readonly` mode.
  The internal `_File` owns an ordinary buffered binary reader, with no
  compression and a positive size divisible by 2,880. Assume the path,
  contents and descriptor remain stable and the underlying file stays
  intact as long as any mapped array survives. Streams, update and append
  modes, compressed files and other unrecognized handles stay with Astropy.
* For construction require `checksum=False`, no provided header, a boolean
  `ignore_missing_end` and only the recognized internal options if supplied
  (`save_backup=False`, `uint=True`, boolean `do_not_scale_image_data`).
  Unsupported HDUs and options use the original constructor. A subsequent
  header lookup has its own checks even if Astropy constructed that HDU.
* The [layout reader](../../../rust/src/fits_getheader.rs) and
  [field checks](../../../rust/src/fits_getheader/info.rs) restrict an HDU
  to 1–16 complete header blocks with printable cards, END and space
  padding. Only an ordinary `SIMPLE=T` primary at offset zero or an
  `IMAGE` extension with `PCOUNT=0` and `GCOUNT=1` is eligible. Require
  `EXTEND=T` in a primary unless a nonempty image without that card fills
  the file. Allow rank zero or 1–4 positive axes, checked byte products and
  complete padded payloads. Supported `BITPIX` values are 8, 16, 32, 64,
  −32 and −64. The only allowed scaling is the exact pair `BSCALE=1`,
  `BZERO=2147483648` on nonempty 32-bit integer images. There is no
  `BLANK` sentinel, compressed image, table or headerlet in this shortcut.
  See the [image read grammar](../development373/PROOF.md#conditions-for-a-direct-read)
  for allowed passive metadata. These checks apply afresh at each offset.
  Astropy can continue to another HDU even when one delegates.

## State transitions to preserve

1. Astropy's [list traversal](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/hdu/hdulist.py#L1280-L1381)
   requests an HDU. Check the open descriptor's size. Preview up to eight
   blocks with `pread` and at most eight more if needed. This leaves the
   logical and raw cursors alone. A declined preview hands the original
   reader the same file. For a candidate, repeat Astropy's one-block reads
   on the buffered file, comparing every byte against the preview. On a
   mismatch seek back before delegating.
2. Replace the basic header scan and class selection in
   [`_readfrom_internal`](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/hdu/base.py#L417-L539).
   Pass a temporary mapping with dimensions in FITS order, structural
   fields and checksum membership to the actual
   [image constructor](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/hdu/image.py#L45-L147).
   The base constructor uses [presence of CHECKSUM and DATASUM](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/hdu/base.py#L145-L173)
   to set the output mode. No values from this temporary mapping become
   the public cards. Set the original file, offsets and padded length,
   discard the temporary header and retain the full padded string.
3. [`readfrom`](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/hdu/base.py#L332-L365)
   seeks to the same next boundary. The list still controls insertion,
   [EXTEND processing](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/hdu/hdulist.py#L959-L989),
   lazy or eager traversal, indexing and errors at the end of the file.
   Accessing `.section` or `.data` uses Astropy's own code. Two reads of
   the same loaded HDU see its cached objects. Different images can have
   disjoint views on the same mapping.
4. On a [delayed header request](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/header.py#L1920-L1945),
   independently recheck the raw text, class, open file, offsets and sizes.
   When the [card scan](../development370/PROOF.md) also succeeds, install
   a fresh editable Astropy header and clear `_header_str`. Further
   lookups return that object, with any user edits. Outside the scope,
   after close or if a check declines, the original descriptor handles
   any outstanding parse. No separate file or object cache is retained.

## Mathematical results

[44 solver checks](prove.py) establish bounded preview and read intervals,
unique coverage of each header byte, the final logical cursor after 1–16
full reads, the padded next offset and non-overlap of ordered pixel
intervals. A bit-vector model checks the unsigned 32-bit quality conversion
against a high-bit flip and exact widened arithmetic. The remaining
[shared lemmas](../development373/prove.py) cover axis order, linear and
byte indices, the 256 flag, cutout bounds and the range of partial sums.

Every implication requires satisfiable premises and an unsatisfiable
counterexample query. The model assumes correct field extraction, stable
file contents, successful full reads and the stated buffer layout. It
proves neither the Rust and Python implementations nor Astropy's runtime,
allocation, lazy parsing or file operations.

## Empirical checks

Local release wheels on all three Python versions above gave the following
results per interpreter.

* The [installed fixture comparison](installed.py) matched six traces on
  each of 51 files. Of 306 comparisons, 188 succeeded and 118 raised the
  same error (36 `KeyError`, 76 `IndexError`, six `OSError`). The traces
  had 16 warnings. Rust supplied 156 primaries, 65 extension images and
  189 header expansions. Astropy supplied 298 other HDUs.
* The [single-byte screen](screen.py) used 19 byte values on six layouts.
  Of 95,988 position/value pairs, the scanner admitted 12,342. All those
  traces agreed, including the selected image and header. This count
  includes unchanged byte choices. The 83,646 declined pairs are outside
  this comparison.
* [21 upstream FITS test modules](upstream.py) matched by test and phase
  under the original bindings and in scope. Each run had 1,017 passes,
  21 skips, six deselections and five warnings. Remote and huge-memory
  cases are excluded. The scoped run used 518 primary shortcuts, 323
  extension shortcuts and 872 Rust header expansions.

[Observations](observations.py) include buffered and raw cursor positions,
partially populated lists, internal field types and values, full padded
header strings, materialized card state, data load state and arrays after
close. [Additional cases](../../../tests/test_fits_open.py) exercise
checksums, named and numbered access, damaged suffixes, strict memory
mapping, scaling, replacement, edits, alternate reader bindings, aliases,
threads, exceptions and generated files. [Example tests](../../../tests/test_fits_open_images.py)
also check reference identity under repeated indexing, ordered arrays,
flag counts, exact crop and sum values, invalid inputs and output conflicts.

## Remaining gaps

Finite fixtures and a bounded byte screen cannot exclude a difference on
unseen card combinations, other dialects, multiple defects, I/O failures,
unusual mapping behavior or resource exhaustion. Exact work and filesystem
side effects differ because the preview performs extra reads. Traceback
and warning locations, timing, object addresses, races, arbitrary import
hooks and pre-existing patches are outside these claims. No universal
FITS conformance or end-to-end equivalence proof is claimed.

## Reproduce

```bash
uv sync --locked --python 3.12
export PYTHONPATH="$PWD/src:$PWD" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
study=docs/benchmarks/development374
uv run --locked --no-sync python -B -m pytest -q tests/test_fits_open{,_images}.py
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -B "$study/screen.py"
uv run --locked --no-sync python -B "$study/installed.py"
out=$(mktemp -d)
for arm in stock scope; do
    uv run --locked --no-sync python -B "$study/upstream.py" "$arm" "$out/$arm.json"
done
cmp "$out/stock.json" "$out/scope.json"
```
