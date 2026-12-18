# Contract for the binary FITS writer

The [scope](../../../src/rastropy/_fits_pack.py) intercepts the private HDU
construction inside Astropy 7.2.4's
[write_table_fits](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/connect.py#L459-L512).
It leaves the public `fits.table_to_hdu` conversion alone. Astropy still
handles format selection, encoding mixins, building the HDU and header,
overwriting, opening, writing, padding and closing the file.

## Assumptions and dispatch

* Main thread, ordinary synchronous execution, original participating
  bindings, little-endian CPython and NumPy 2.4.6 or 2.5.5. Require valid,
  stationary input buffers and sufficient memory. Use a fresh path, an
  ordinary overwrite request or a BytesIO destination. Append and named
  extensions take the original path.
* After Astropy's mixin encoding, require an exact unmasked Table with
  1–256 ordinary one-dimensional Columns of the same length. Allow
  4,096 through 67,108,864 rows with at most 512 MiB of packed records.
  The byte limit applies to the record array alone. Copies of strided
  input columns, a stream, the table and the result can use more.
* Support signed 16-, 32- and 64-bit integers, unsigned bytes, binary32
  and binary64 floats, and fixed-width byte strings up to 4,096 bytes.
  Require simple ASCII identifiers no longer than 48 characters. An index
  may be attached. Exclude units, masks, display formats, descriptions,
  nonempty metadata, object fields, vectors and pseudo-unsigned scaling.
  These cases go through Astropy unchanged.
* Require Astropy to write one non-overlapping field per scalar in
  insertion order, and NumPy assignments between opposite byte orders of
  the same scalar type to preserve all bits. A schema change, custom
  hooks, low memory, concurrent mutation, frame introspection and
  untested versions are outside this argument.

## Argument and machine checks

For a row of width S, field width w, offset o and row number r, byte b of
the field occupies rS + o + b. Astropy first builds a native structured
array, then fills a FITS record array and temporarily reverses each
little-endian numeric field for output. In the absence of type conversion
or scaling, composing those copies either preserves the bytes or reverses
each field once. The [Rust kernel](../../../rust/src/fits_pack.rs) uses
the source byte order to choose exactly that mapping. It treats floating
point as bytes, preserving signed zero and NaN payloads.

Offsets are prefix sums of positive widths. Every tile starts on a row
boundary. The last shifted chunk for a field has S − o bytes, at least
w. No chunk reads across a source word or overwrites another field.
Consecutive tiles partition the output. The Rust allocation is private
and retained by the NumPy views until Astropy finishes the write.
The [Z3 model](prove.py) checks reversal, bounds, disjointness and
progress. This proves arithmetic facts, conditional on the model.
It does not prove Rust code generation, PyO3 or upstream library behavior.

For string fields the writer keeps Astropy's padding logic. If every
byte in every string is in the range 33–126 and the conversion cache
is empty, copying the raw string field onto itself and stripping spaces
would be an identity. Only on that private record is this step skipped.
Any NUL, space or byte outside the range retains Astropy's conversion.
The scope triggers the original length and metadata access, including
the first-column cache. It restores its own binding on exit, leaves a
foreign replacement alone and uses no persistent result cache.

## Empirical evidence

* [Differential tests](../../../tests/test_fits_pack.py) compare file and
  stream bytes, final position, return values, warnings, failure type
  and arguments, metadata, column values and index state. Tests exercise
  edited indexed tables, failed overwrite, masking, unsupported schemas,
  special floats, padding, reversed and unaligned arrays and scope lifetime.
* The [Astropy connection suite](upstream.py) gave 173 passes and eight
  identical skips per configuration on Python 3.12. The dispatch counter
  was empty. This checks compatibility with those calls. The dedicated
  tests and unscored survey audits exercise the native writer.
* [An independent oracle](oracle.py) checks each input hash and works
  directly on the two header blocks and the 75-byte SDSS records.
  It sorts groups by the fifth numeric field and hashes the selected
  records and FITS padding. For the larger test it changes only NAXIS2,
  repeats the ordered record block eight times and computes the padding
  again. It also hashes the eight input columns separately. It uses
  neither Astropy I/O nor the Rust packer to derive these bytes.
* The [verifier](report.py) checks visit order, clock nesting, audit
  dispatch, input identities, prior Astropy observations and the
  independent hashes. Timed visits do not capture dispatch. The raw
  records preserve per-process high-water marks, so memory cannot be
  attributed to a particular method.

The tests sample the supported space. They leave exhaustive upstream
equivalence, allocation failures, unusual file systems and arbitrary
third-party extensions unproved. The catalog timings apply only to
the recorded data, versions, machines and file cache conditions.

## Reproduce from the repository root

For a fresh timing run, follow the [hosted procedure](../../../.github/workflows/sdss-fits-write.yml)
at the [measured revision](https://github.com/BowangLan/rastropy/tree/6240b1a9caae18451578aa95e2e6ccba8d4ca2fe).
To verify archived results on the current branch, use the release extension
and the following commands. Add `--git` to the report invocation in a full
clone to verify source hashes against Git history.

```sh
export PYTHONPATH="$PWD/src:$PWD"
study=docs/benchmarks/development346
uv run --locked --no-sync python -B "$study/report.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/charts.py" --check
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -B -m pytest -q tests/test_fits_pack.py tests/test_fits_writer_charts.py
tmp=$(mktemp -d)
for mode in stock rust
do
  uv run --locked --no-sync python -B "$study/upstream.py" "$mode" "$tmp/$mode.json"
done
cmp "$tmp/stock.json" "$tmp/rust.json"
```

To reconstruct the byte oracle, first create the three pinned input
files with the original catalog preparation. The oracle verifies those
hashes before interpreting any row.

```sh
curl -fsSL https://das.sdss.org/va/qsocat/dr7qso.dat.gz -o "$tmp/dr7.dat.gz"
uv run --locked --no-sync python -B - "$tmp" <<'PY'
from pathlib import Path
import sys
from docs.benchmarks.development335.measure import prepare, SIZES

root = Path(sys.argv[1])
for size in SIZES:
    prepare(root / "dr7.dat.gz", size, root / f"{size}.fits")
PY
uv run --locked --no-sync python -B "$study/oracle.py" "$tmp" | cmp - "$study/oracle.json"
```
