# When does an unsigned FITS read agree with Astropy?

`rt.accelerate_fits_getdata(unsigned=True)` keeps the call to
[`fits.getdata`](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/convenience.py#L130-L266).
It extends the [unscaled reader](../development373/PROOF.md) to a subset
of [pseudo-unsigned images](https://docs.astropy.org/en/stable/io/fits/index.html#unsigned-integers).
The default option remains `False`. This is a statement about Astropy
7.2.4 and the specified runtime. No equivalence claim covers all FITS files.

## Preconditions and dispatch

The [unscaled conditions](../development373/PROOF.md#conditions-for-a-direct-read)
still apply to the machine, interpreter, NumPy, original classes, methods,
source files, options, thread, file stability, HDU selection and limits.
Use stock little-endian Linux CPython with the GIL, 3.11 with NumPy 2.4.6
or 3.12–3.13 with 2.5.5. Assume ordinary local read access with sufficient
memory and no concurrent changes to files, bindings or buffers. The option
itself must be a Python boolean. This is a Rastropy argument.

* [Rust](../../../rust/src/fits_getheader/info.rs) also accepts nonempty
  image planes of rank 1–4 with one `BSCALE` and one `BZERO`. They must be
  exactly 1 and 32,768, 2,147,483,648 or 9,223,372,036,854,775,808 for
  `BITPIX` 16, 32 or 64 respectively. Require right-aligned decimal
  digits ending in column 30. An optional decimal point with zero or
  more fractional zeroes and an optional `E+00` are allowed within
  the field. No general float rounding or tolerance. A selected plane
  must fit within 2³⁰ bytes.
* The wider [layout check](../../../rust/src/fits_getheader.rs) accepts
  a primary `FILTER` card in the Palomar controller’s `'i'      '` form
  with one ASCII letter and an optional comment. It passes the original
  card through unchanged. The exception does not apply to structural
  keywords.
* The [Python wrapper](../../../src/rastropy/_fits_getdata.py) delegates
  additional options, unrecognized cards, `BLANK`, ambiguous scales,
  truncated files, unsupported targets or a strict `memmap=True` on the
  scaled plane. This keeps Astropy’s own error type and message, including
  its suggestion to set `memmap=False`. The unscaled path can still
  return a mapped view. Existing `getdata` aliases keep their bindings.

## What is proved

For `b` bits let `s` be the signed value of a stored big-endian word and
`H = 2**(b-1)`. The physical value is `s + H` in `[0, 2**b)`. Astropy
[casts then subtracts](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/hdu/image.py#L781-L829)
in unsigned arithmetic. The result is `(s - H) mod 2**b`, which equals
`s + H` because `2*H = 2**b`. Toggling the high bit exchanges the two
halves of the range. Reversing the bytes puts the result in host order.

[The Z3 model](prove.py) checks the widened physical value, modular
subtraction, the byte operations of both [Rust loops](../../../rust/src/fits_image.rs),
invertibility, bounded disjoint words, disjoint copy buffers and example
flag bits at all three widths where applicable. It reruns the shared
scan, offset, shape, selection and example lemmas, including the bound
on a sum of five unsigned 16-bit pixels. All 59 checks require satisfiable
premises and an unsatisfiable negated conclusion. This proves the model.
It assumes correct typed reads, valid addresses, accepted headers and
the stated integer semantics. It does not prove Rust, Python, the FITS
parser, filesystem behavior or the NumPy implementation.

## What is tested

The reader uses Astropy’s `_File.readarray` on the same descriptor that
was inspected. It reads bytes of the original width. The copy route
allocates a fresh C-contiguous output. The private route requires a new
writable owner from a nonmapped read, a matching view and exclusive
references. It releases the view before reshaping that owner. A mismatch
uses the copy route. Both return a native unsigned array with `base is None`.
A requested header keeps Astropy’s own cards, including lazy fields.
The file is closed even when conversion raises.

* [Differential tests](../../../tests/test_fits_unsigned.py) compare pixel
  bytes, dtype, shape, strides, flags, ownership, card state, duplicate
  lookup, edits and serialization, file contents, warnings, exceptions,
  fallback, context isolation and restoration. They cover all 65,536
  16-bit patterns, boundary words at each width, singleton axes and
  72 deterministic generated examples. The 1 GiB boundary uses synthetic
  size plans and checks selection before reading data.
* [Single-byte mutations](screen.py) of four small primary and extension
  layouts gave 45,598 candidates. The checks declined 36,492. Each of
  9,106 accepted private reads matched stock with `header=True`. Declined
  candidates were counted and excluded from that differential check.
* Across 51 installed FITS files, 408 calls per arm gave 210 successes,
  198 exceptions and 16 warnings on each tested Python. The scope handled
  three unsigned and 34 plain reads directly and delegated 371 calls.
  [Installed test replay](upstream.py) on 3.12 matched 933 passes,
  16 skips and three deselections per arm. Its eight direct calls were
  all unscaled. The replay measures compatibility with the wider scope.
* The [M13 example](../../scripts.md#sum-unsigned-ccd-images) produced
  byte-identical FITS files with five direct unsigned reads.

Untested combinations of metadata, platform-specific mapping failures,
resource exhaustion, side effects of hostile hooks and concurrent mutation
remain gaps. No exhaustive file grammar or proof of observational
equivalence for arbitrary subclasses is implied.

## Reproduce

```bash
uv sync --locked --python 3.12
export PYTHONPATH="$PWD/src:$PWD" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
study=docs/benchmarks/development376
uv run --locked --no-sync python -B -m pytest -q tests/test_fits_unsigned.py
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -B "$study/screen.py"
uv run --locked --no-sync python -B "$study/screen.py" --installed
out=$(mktemp -d)
for arm in stock scope; do
  uv run --locked --no-sync python -B "$study/upstream.py" "$arm" "$out/$arm.json"
done
cmp "$out/stock.json" "$out/scope.json"
```
