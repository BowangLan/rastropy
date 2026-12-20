# What can change when reading a FITS image?

The baseline is Astropy 7.2.4's [`getdata`](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/convenience.py#L130-L266).
The [scope](../../../src/rastropy/_fits_getdata.py) changes
`astropy.io.fits.getdata` and `astropy.io.fits.convenience.getdata`.
It leaves previously imported functions alone. No file, array or header
cache survives a call.

## Conditions for a direct read

* Use a stock little-endian Linux GIL build of CPython 3.11 with NumPy
  2.4.6 or 3.12/3.13 with NumPy 2.5.5 and the release extension.
  Assume default FITS options and the original package files, HDU
  registry, classes and methods. The [shared](../../../src/rastropy/_fits_getheader.py)
  [guards](../../../src/rastropy/_fits_info.py) and the extra array
  checks test source identities, bindings, configuration, main thread,
  active context and backend. The wrapper restores only its own bindings.
* Use a regular stable local file with a `str` or `PosixPath` ending in
  `.fits`, no leading `~`, colon or NUL, and a positive length divisible
  by 2,880. The path, descriptor, file and configuration must stay stable
  during the call. Keep a mapped file intact for the lifetime of its
  returned array. No concurrent writes or truncation.
* Omit the selector or pass one exact `int` in 0–127, by position or
  `ext=`. Optional `header` and `memmap` must be `None` or plain booleans.
  Keep `lower`, `upper`, `view` at `None`. Named HDUs, file objects,
  explicit checksum requests, extra options and unsupported calls go to
  the original function. This includes invalid combinations and their
  exceptions.
* The [layout parser](../../../rust/src/fits_getheader.rs) and
  [image checks](../../../rust/src/fits_getheader/info.rs) restrict each
  visited HDU to 1–16 header blocks and complete padded data. They check
  at most 128 HDUs, canonical controls in order, bounded arithmetic,
  ordinary image dimensions and [restricted FITS cards](../development370/PROOF.md).
  A selected primary or `IMAGE` extension must have 1–4 positive axes,
  `BITPIX` in `8, 16, 32, 64, -32, -64`, no scaling, blank sentinel or
  compression. Extensions require `PCOUNT=0` and `GCOUNT=1`. A primary
  missing `EXTEND=T` is eligible only if it omits the key and a nonempty
  primary image fills the entire file.
* The walk may skip an empty image, [restricted binary table](../development372/PROOF.md),
  unsigned 32-bit image stored with the conventional scale and offset,
  or opaque HST headerlet (`XTENSION` and `EXTNAME` both `HDRLET`,
  `COMPRESS=F`, a single positive axis of whole 2,880-byte blocks of
  8-bit data). Selecting one of these delegates. The reader also allows
  certain passive metadata, including conventional quoted `DATASUM`
  and `CHECKSUM` strings and Hubble image `DP1`, `DP2`, `D2IM1` or
  `D2IM2` records with a single positive digit for `NAXES`, `EXTVER`,
  `AXIS.1` or `AXIS.2`. The default call does no checksum verification.

The code defines the precise accepted subset. Files that fail a check
are reopened through the original API. There is no general FITS validator
here. Keep nonstandard processing and custom readers outside the scope.

## Why the arrays and headers should agree

1. The default selects a nonempty primary. With an empty primary Astropy
   asks for the length of the HDU list, then tries **only HDU 1**. The
   shortcut checks the rest of the file to EOF in that case. A later
   invalid extension can still produce an Astropy warning or failure.
   An explicit selector visits only the required prefix. In particular,
   `ext=0` on an empty primary retains the original failure.
2. The walk starts at zero and advances by the validated header length
   and padded payload. A byte already in the lookahead window stays at
   the same file offset. The selected data start on the first byte after
   its padded header. A checked product gives the pixel count. FITS
   increments axis 1 first, so a C-contiguous array has the axis lengths
   in reverse order.
3. The same descriptor is rewound and passed to Astropy's
   [`_File.readarray`](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/file.py#L326-L454).
   The reader uses Astropy's native dtype for `BITPIX`, then the
   [big-endian view](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/hdu/image.py#L768-L792).
   For an unscaled image no arithmetic changes the bytes. A private
   1-D backing array for `memmap=False` and a copy-on-write mapping for
   mapped reads remain reachable through the returned view. Close the
   file in a `finally` block, including on read errors.
4. With `header=True` the selected bytes also feed the
   [editable header builder](../development370/PROOF.md). Astropy owns
   the cards and lazy value parsing. Reproduce the primary
   [`EXTEND` lookup](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/hdu/hdulist.py#L959-L989)
   when present. Omitting the key in a multi-HDU file can trigger a
   header edit, so that case goes back to Astropy.

## What is proved

[36 solver checks](prove.py) cover the bounded read windows from the
[summary study](../development372/prove.py), selection cases, rank 1–4
linear-index identities, an induction step for the flat index, byte
positions and bounds for widths 1, 2, 4 and 8. They also cover the
bit-256 test on big-endian 16-bit values, the fixed crop bounds and the
range of each sum of up to five unsigned 16-bit inputs. These are
mathematical implications given the stated dimensions, counts, limits
and selector flags. They assume the parser supplied the correct fields
and an intact byte stream. They do not establish that the implementation
satisfies every premise or prove the file, memory or parser behavior.

## What was compared

Local release builds on all three supported Python versions gave the
same observations in each of the following checks.

* [Astropy's installed data](installed.py) supplied 51 FITS files and
  five public call forms per file. Results agreed in all 255 comparisons,
  including 117 exceptions and nine warnings. Rust handled 10 array
  returns and 14 array-plus-header returns. Astropy handled 231 calls.
  Checks cover base chains, flags, dtype, strides, bytes (or materialized
  object values), mapped file state and the lazy header snapshots before
  and after serialization.
* [One-byte screen](screen.py) tried 115,786 position and byte pairs
  from a fixed set of 19 byte values on seven layouts. It includes the
  original byte when present in the set. All **16,205 admitted** pairs
  matched for `header=True`. The other 99,581 were declined and excluded
  from the comparison. This screen does not test their fallback results.
* [Upstream FITS cases](upstream.py) had identical per-test outcomes
  with the original bindings and the scope. Each run had 933 passes,
  16 skips, three deselections and four warnings. Eight routed reads used
  Rust and 40 delegated. The suite excludes remote and huge-memory marks.
* [Differential tests](../../../tests/test_fits_getdata.py) also exercise
  integer boundaries, floating point bit patterns, returned view lifetime,
  mutations, later file replacement, card and index state, configuration,
  nested scopes, aliases, threads, read failures and malformed suffixes.
  An initial 3.11 run used a wheel built before the headerlet change and
  missed its expected route. Rebuilding from the same sources as 3.12
  and 3.13 fixed that discrepancy. [Example tests](../../../tests/test_fits_image_reads.py)
  compare pixel counts and FITS exports and check invalid inputs.

## Remaining gaps

This is finite differential evidence. Unseen combinations of metadata,
multiple defects, nonstandard HDUs and platform-specific memory-map
fallbacks could expose a discrepancy. The tests do not cover every
resource failure, changing file, import hook, external patch, filesystem
side effect, warning location or array allocation address. They do not
prove true equivalence for all possible FITS byte streams. A declined
call may incur extra file access before it reaches Astropy.

## Repeat the checks

```bash
uv sync --locked --python 3.12
export PYTHONPATH="$PWD/src:$PWD" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
study=docs/benchmarks/development373
uv run --locked --no-sync python -B -m pytest -q tests/test_fits_{getdata,image_reads}.py
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -B "$study/screen.py"
uv run --locked --no-sync python -B "$study/installed.py"
out=$(mktemp -d)
for arm in stock scope; do
    uv run --locked --no-sync python -B "$study/upstream.py" "$arm" "$out/$arm.json"
done
cmp "$out/stock.json" "$out/scope.json"
```
