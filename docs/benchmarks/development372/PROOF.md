# What `fits.info` promises here

The reference is [Astropy 7.2.4's convenience function](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/convenience.py#L810-L850).
It opens a file, obtains the [HDU list summary](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/hdu/hdulist.py#L1099-L1143)
and closes it. We replace the file inspection step for a subset of local
files. We call that same list formatter with each HDU's summary. We do
not change `HDUList.info`, previously imported aliases, or `fits.open`.

## What can use the shortcut

Use the [explicit scope](../../../src/rastropy/_fits_info.py) with
`fits.info(filename)`, `output=False`, or an exact `io.StringIO` or
`io.TextIOWrapper`. A default output resolves to the current `sys.stdout`.
Other options, including explicit checksum verification and missing-END
policies, go through the original. Both the FITS and convenience module
functions must have the expected identity. A saved wrapper outside its
owning context takes the reference route. On exit we restore a binding
only if we still own it.

Use a stable, ordinary, readable, regular file, named by an exact `str`
or `PosixPath` ending in `.fits`. Names with colons, leading tildes or
nulls are excluded. The [live checks](../../../src/rastropy/_fits_getheader.py)
inherit the [direct reader's prerequisites](../development371/README.md).
Use little-endian Linux and standard GIL-enabled CPython with Astropy
7.2.4, Python 3.11 with NumPy 2.4.6 or Python 3.12/3.13 with NumPy 2.5.5.
Require the original module sources and selected method bindings, the
default FITS configuration, standard HDU classes, an enabled backend,
the main thread and the owner's active context. Extra checks cover
class defaults, summary methods, dtype mapping and the output formatter.

The [shared grammar](../../../rust/src/fits_getheader.rs) and
[summary checks](../../../rust/src/fits_getheader/info.rs) are authoritative.
The file must consist of 1–128 complete HDUs, including the primary,
with 1–16 header blocks each and a length divisible by 2,880. Require
canonical `SIMPLE=T`, `BITPIX`, axes and `EXTEND=T` in order. Extensions
are ordinary `IMAGE` or `BINTABLE` with `PCOUNT=0`, `GCOUNT=1`. For basic
integer and card syntax see [the editable reader](../development370/PROOF.md).
There can be up to four axes. Image dimensions must be positive when
present. A table has a positive row width, zero or more rows and 1–999
fields, with a single quoted `TFORMi` per field. Formats are restricted
to a decimal repeat count (optional) and one of `LXBIJKAEDCM`.

For summaries only we also accept blank scalar values in unrelated
metadata, a primary `EXTNAME='PRIMARY'` or `EXTVER=1`, a conventional
16-character alphanumeric `CHECKSUM` string, and unsigned 32-bit image
storage with both `BSCALE=1` and `BZERO=2147483648`. Astropy's default
call does not verify checksums. The filter checks the layout needed for
the summary. Passing it does not establish FITS validity or data integrity.

## Why the output should agree

1. Each accepted HDU begins at the previous padded end. Rust checks
   dimensions, products and padded extents before reporting a span.
   The Python loop advances by that span. It can reuse the end of a
   previous read, extend a partial window or seek over an unread payload.
   It can read some data bytes but never constructs a pixel or table array.
   Only exact coverage to EOF yields a result. Failure on even the last
   HDU discards all provisional rows before restarting with Astropy.
2. Each ordinary card contributes one entry. `CONTINUE` belongs to
   its preceding string. `END` and padding contribute none. Use the
   literal extension name with trailing spaces removed and the integer
   version, or the class defaults if absent. For an [unloaded image](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/hdu/image.py#L865-L899),
   return the FITS axis order and stored dtype, including the rescaling
   text for unsigned 32-bit images. Rank zero gives `()` and no format.
   For an [unloaded table](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/hdu/table.py#L556-L584),
   use `NAXIS2` and `TFIELDS`, and join the formats in field number
   order. Empty trailing fields match the formatter's padding.
3. The original formatter adds the zero-based index and returns fresh
   ordinary tuples in a list for `output=False`. It reads the same
   filename for text output, writes the joined lines, adds the final
   newline and flushes. Output exceptions propagate, with no second
   write attempt. The input descriptor closes even on this path. The
   next call opens the file again. No result or file handle is cached.

## What is proved

[prove.py](prove.py) uses Z3 to check 15 properties of an explicit
arithmetic model. Assuming the accepted header occupies 1–16 blocks,
the data span is correct and padded and the file is stable, it checks
initialization, forward progress, disjoint bounded reads, read extension,
the retained suffix and its absolute byte positions, termination with
no suffix at EOF, and an upper bound of 16 newly read blocks per HDU.
It also checks the wrapping ASCII predicate for all byte values, card
count arithmetic and one-based format indexing. The induction step
requires a valid Rust layout and complete system reads. This is not
a proof of the parser, Astropy's behavior, binaries or operating system.

## What was compared

* [Python tests](../../../tests/test_fits_info.py) compare typed values,
  row ownership, text, positions, output order, writer errors, warnings,
  malformed files and changes between calls. They exercise mixed HDUs,
  block boundaries, the HDU limit, short reads, scope cleanup, changed
  bindings and configuration, nested calls and threads. Rust tests cover
  partial buffers, format order and the separate editable grammar.
* [Single-byte screen](screen.py) tries 82,270 position/value pairs in
  five layouts, including a Kepler-like header and a three-HDU file
  with unsigned quality flags. All 12,797 admitted trials matched the
  original. The other 69,473 were declined and excluded from that
  comparison. The screen is finite and includes unchanged bytes.
* [Installed files](installed.py) compares 51 bundled files in three
  modes including warnings, exception outcomes, stream text and typed
  rows. Of 153 calls, 33 used Rust and 120 used Astropy. There were
  three matching exceptions and nine matching warnings.
* [Installed tests](upstream.py) compare outcomes with and without the
  scope. On Python 3.12 each arm passed 933 tests, skipped 16 and
  deselected three, with four warnings. Of the 27 observed `fits.info`
  calls, 18 used Rust. Passing a test does not imply it exercised Rust.
* [Independent reader](inputs.py) derives [222 expected HDU summaries](reference.json)
  from 56 public files, including card
  counts, image shapes, table dimensions, field formats and report text.
  This reader is deliberately specific to the pinned files.

## Still open

Assume valid files in this grammar, ordinary stable I/O, sufficient
memory, original dependencies, no concurrent changes to files or
bindings and well-behaved output streams. We do not claim equivalence
for all corrupt files, custom runtime hooks, races, unusual stream truth
tests, resource exhaustion, system-call counts, warning source locations
or traceback internals. A failed speculative scan can cause extra reads.
The checks do not rule out an unrecognized header convention, an
unintercepted monkey patch or an untested multi-card interaction. A
new version of Astropy needs a fresh review and comparison.

## Repeat the checks

From the project root on the supported Linux builds, with Rust and uv
installed, use the selected Python version in `uv sync`.

```bash
uv sync --locked --python 3.12 --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
export PYTHONPATH="$PWD/src:$PWD" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
study=docs/benchmarks/development372
uv run --locked --no-sync python -m pytest -q tests/test_fits_info.py tests/test_native_buffers.py
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -B "$study/screen.py"
uv run --locked --no-sync python -B "$study/installed.py"
out=$(mktemp -d)
for arm in stock scope; do
    uv run --locked --no-sync python -B "$study/upstream.py" "$arm" "$out/$arm.json"
done
cmp "$out/stock.json" "$out/scope.json"
```
