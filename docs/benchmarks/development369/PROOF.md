# When does one FITS keyword match Astropy?

Use [the same call through the module](../../fits-images.md#reading-one-keyword-from-each-exposure)
inside `rastropy.accelerate_fits_getval()`. For the admitted inputs the
contract is the type and value of the scalar, including signed zero,
or the exception class, arguments and message. Check warning category,
message and order. Leave the file unchanged. Restore each wrapped binding
the scope still owns, including after exceptions.

## Assumptions and admission

* The [wrapper](../../../src/rastropy/_fits_getval.py) targets little-endian
  Linux CPython 3.12, NumPy 2.5.5 and Astropy 7.2.4. It checks four Astropy
  source digests, selected method identities, the main thread, execution
  context, backend and configuration. Use the original unmodified packages,
  ordinary Python file I/O, lazy HDU loading, whitespace stripping, standard
  HDUs and stock settings. Guards detect selected changes to dependencies.
  They cannot rule out arbitrary monkeypatches, audit hooks or reentrant code.
* An exact `str` or `pathlib.PosixPath` names an ordinary readable local
  `.fits` file, whole 2,880-byte blocks, with no colon, tilde prefix or
  null. The file and path must be stable during one read. Use default
  arguments, positional integer zero or `ext=0`. The exact `str` query
  has one to eight ASCII letters, digits, underscores or hyphens. It
  excludes `COMMENT`, `HISTORY`, `END`, `HIERARCH` and `CONTINUE`.
* The [Rust scan](../../../rust/src/fits_getval.rs) requires printable
  ASCII in fixed 80-byte cards and a primary header ending in the first
  16 blocks. The first four cards have the canonical `SIMPLE=T`,
  `BITPIX=8`, `NAXIS=0` and `EXTEND=T` columns. The first `END`
  and all padding through its block are space-filled after the keyword.
  The primary HDU has no pixels. Subsequent extensions are outside the
  lookup. The code lists excluded structural, scaling and checksum names.
* Ordinary fields have uppercase normalized names padded on the right,
  `= ` at offsets 8 and 9, and a supported scalar or a simple quoted
  value. A quoted value begins at offset 10, contains at least eight
  characters, excludes embedded quotes, `&` and `: `, and ends before
  spaces or a slash comment or the card boundary. For a non-string the
  pre-comment field must be nonblank and use only spaces, digits,
  `+-.EDTF`. That alphabet alone does not guarantee a valid number.
  Astropy parses the complete card and may reject malformed values.
  Blank, history and comment cards are skipped in the index.
* A rejected scan, query, layout, runtime, unsupported extension selector
  or I/O failure goes to the original function. An unsupported path can
  incur an extra stat or read before delegation. The wrapper is visible
  during the block to code that inspects the module. Earlier aliases
  continue to use the original. Other threads and unrelated contexts
  delegate. A nested entry leaves the outer policy in force. No promise
  covers syscall traces, stack frames, traceback locations, scalar object
  identity, access timestamps, out-of-memory behavior or concurrent writes.

## Reasoning and remaining obligations

[Astropy getval](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/convenience.py#L269-L300)
uses an unscaled header. On these files no pixel data needs to be interpreted.
[Header lookup](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/header.py#L151-L180)
selects the first ordinary occurrence. No wildcard, commentary query,
continued string or record-valued keyword is admitted. Scanning in file
order, uppercasing the ASCII query and padding it to eight bytes preserves
that order and key comparison. A missing key raises the same `KeyError`.
For an ordinary string, the first closing quote is unique in its value,
and the only removable whitespace is trailing ASCII space. Retain leading
and internal spaces. Otherwise `Card.fromstring(image).value` receives the
unchanged card. Empty numeric fields that would map to undefined are excluded.

The default rereads up to eight blocks, then up to eight more if necessary.
One reader may reuse its index only after equality of the **entire retained
prefix**, including `END` and padding, even across names. Equality implies
the same deterministic scan and the same selected bytes. A failed scan
cannot publish a partial index. Data returned to Python is owned. No open
file, Python card or mutable view is stored.

With `assume_immutable=True` the caller additionally guarantees stable file
contents, path resolution and read access throughout the block. The context
can then reuse up to 64 headers, evicting the oldest insertion when full.
It checks device, inode, size, nanosecond modification and change times,
and mode. These are useful invalidations, **insufficient to prove equality**.
An undetectable rewrite or access change can give a stale result if the
caller breaks this assumption. The cache is cleared on exit.

[Thirteen Z3 obligations](prove.py) establish arithmetic bounds for the
two reads and slices, padding and normalization facts, a consequence of
prefix equality, first-match order and the insertion bound. These proofs
assume the modeled scan premises. Equivalence of the model to the compiled
program, every legal Astropy parser state, file-system semantics and all
warning paths remains unproved. The arguments above are code review and
the following evidence is empirical.

## Reproduce the tests

From the repository root after installing the release build with uv, use
a fresh temporary folder. The last two commands fetch 40,651,200 bytes
of [JWST program 1128](https://www.stsci.edu/jwst-program-info/program/?program=1128)
from MAST. Reprocessing can change filenames or content. The
[manifest](input.json) requires the exact measured bytes.

```bash
study=docs/benchmarks/development369
export PYTHONPATH="$PWD/src:$PWD" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
out=$(mktemp -d)
uv run --locked --no-sync python -B -m pytest -q tests/test_fits_getval.py tests/test_jwst_exposure_groups.py tests/test_native_buffers.py
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -B "$study/screen.py"
for arm in stock ordinary fixed; do
    uv run --locked --no-sync python -B "$study/upstream.py" "$arm" "$out/$arm.json"
    cmp "$out/stock.json" "$out/$arm.json"
done
uv run --locked --no-sync python -B "$study/inputs.py" "$out/exposures" --fetch | cmp - "$study/reference.json"
uv run --locked --no-sync python -B "$study/field_check.py" "$out/exposures"
```

* [Public calls](../../../tests/test_fits_getval.py) compare both modes
  with stock Astropy on file edits and replacement, metadata collisions,
  duplicates, offsets, long values, invalid inputs, saved aliases, scope
  restoration, configuration and 150 generated scalar examples.
  [Exposure tests](../../../tests/test_jwst_exposure_groups.py) cover
  repeated paths, ordering, missing keys, imprints and bad nod steps.
* [Single-byte screen](screen.py) tries 98 choices at each of 722 offsets
  of one header. All 30,255 admitted cases matched Astropy, including
  374 misses. Another 40,501 required delegation. This covers a finite
  neighborhood of one layout and one selected query per offset.
* [Ten installed FITS suites](upstream.py) yielded identical ordered
  outcome lists after sorting by test for all three arms on the test
  host. Each had 519 passes, five skips, one deselection and four warnings.
  The 16 intercepted calls per scoped run **all delegated**. These
  upstream tests provide regression coverage for fallback only.
* [File-level gate](field_check.py) compares all 183 named fields plus
  a missing key on each of 15 pinned rate files with stock Astropy.
  Each mode matched 1,350 direct text values, 1,395 Astropy-parsed scalars
  and 15 missing-key exceptions, with no warnings. A separate
  [raw-card reader](inputs.py) reconstructs the selected names and nod
  groupings without Astropy or Rastropy. This is an exposure-selection
  example, with no reduction or science validation claim.
