# What must match in an editable FITS header?

[Use the context](../../fits-images.md#reading-editable-headers) for
`fits.getheader(path)` or `fits.getheader(path, ext=1)`. The public
[Astropy function](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/convenience.py#L99-L128)
opens an HDU list, gets the chosen header and closes the file. The
[wrapper](../../../src/rastropy/_fits_getheader.py) can instead build
that header from a bounded prefix. The result must still be an editable
Astropy `Header` with independently allocated `Card` objects.

## Contract

* Preserve the ordered cards, duplicate occurrences, blank and commentary
  cards, long strings, values and their types, comments, index lists,
  modification flags and lazy state. Preserve changes through edits,
  copies, serialization and a later reopen. Keep results usable after
  the file closes. A read cannot write to the file.
* Match error type, arguments and text, warning category, message and
  order, and caller-owned file positions and open state. The wrapper
  passes every stream to Astropy. Wrong arguments, unsupported layouts
  and failed file accesses go through the original function.
* Only module lookups of `fits.getheader` and
  `fits.convenience.getheader` are wrapped. Code already holding a
  function retains that binding. A function that calls back into the
  module can still use this scope. For example `getval` normally calls
  `getheader`. Either nesting order works with the
  [keyword-only scope](../development369/PROOF.md). An active replacement
  of `Header.fromstring`, including `accelerate_fits()`, disables the
  direct header shortcut. An outermost exit restores owned bindings on
  success or exception and leaves third-party replacements alone.
* This assumes unmodified official dependencies, standard Python imports,
  ordinary file reads and stable access during a call. Wrapper identity
  is observable inside the context. It is possible to see an extra stat
  or prefix read on an eventual fallback. Call stacks, warning locations,
  counts of system calls, access timestamps, identity of immutable scalars,
  memory exhaustion, arbitrary runtime hooks, concurrent writers and
  reentrant monkeypatches are outside this contract.

## Domain of the direct path

The qualified stack is little-endian Linux CPython 3.12, Astropy 7.2.4
and NumPy 2.5.5. The wrapper checks source digests and selected live
bindings, the owning context on the main thread, the enabled backend,
standard HDU registrations and the FITS configuration. In particular,
require lazy HDU loading, trailing whitespace removal and the stock
record-valued keyword, unsigned, extension name and mapping options.
It does not certify every dependency or detect every possible hook.

A regular local file is named by an exact `str` or `PosixPath` ending in
`.fits` with no colon, tilde prefix or null. Use no extension argument or
an exact integer 0 or 1, positional or `ext=`. The only extra supported
keyword is `do_not_scale_image_data=True`. These files have no scaling
keywords. No metadata or header cache spans two calls.

The [Rust planner](../../../rust/src/fits_getheader.rs) defines the exact
grammar. In brief, require complete 2,880-byte file blocks, a canonical
`SIMPLE=T` primary header, standard `BITPIX`, zero to four axes and
`EXTEND=T` immediately after the dimensions. Nonempty image axes have
positive lengths. Allow `GROUPS=F`. An extension read additionally
requires an empty primary and a canonical first `IMAGE` or `BINTABLE`
extension with `PCOUNT=0` and `GCOUNT=1`. A binary table must use two
axes and eight-bit storage, a positive row width, zero or more rows and
one to 999 fields. Require space for the declared padded data. No other
extension or data body is interpreted.

Header cards are printable ASCII, 80 bytes each, with plain uppercase
names or commentary. Structural integers are right aligned with at most
ten digits. Ordinary fields use `= ` and either a restricted scalar
alphabet or a quoted literal, optionally continuing across consecutive
`CONTINUE` cards. Empty numerics, embedded quotes, ambiguous record
values, conflicting controls, compressed-image conventions, checksums
and scaling markers can force delegation. An accepted byte sequence is
not a certification of all FITS values. The Astropy card parser owns
lazy value interpretation, which can itself raise on access. Each header
ends at a space-padded `END` within 16 blocks.

## Proof and outstanding obligations

* [Sixteen satisfiable model obligations](prove.py) cover whole card and
  padding bounds, alignment, continuation spans, disjoint headers,
  addressing the second header, checked size products, rounding up and
  overflow, empty binary tables, first occurrence order and an edit to
  a distinct location. The 64-bit arithmetic model assumes successful
  checked operations. The edit result assumes distinct allocations.
  The solver proves the stated integer and array implications only.
* By inspection, a primary with no data places the first extension
  immediately after its padded header. The two 16-block limits make a
  32-block prefix sufficient. The planner checks the available padded
  payload, including the zero-row case, without following pointers in
  any data table. It then gives the validated span to the existing
  [card scanner](../../../rust/src/fits_image.rs). The
  [builder](../../../src/rastropy/_fits_image.py) creates a new Header,
  cards and occurrence lists in file order. It asks Astropy to interpret
  ambiguous keywords. All simple values initially stay lazy.
* [HDUList.update_extend](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/hdu/hdulist.py#L959-L989)
  reads the primary `EXTEND`. For binary tables,
  [compression detection](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/hdu/compressed/compressed.py#L384-L399)
  accesses the first card's value. The wrapper reproduces these two
  accesses through the real Astropy objects. Ordinary image extensions
  keep their values lazy. A missing header, impossible span or unsupported
  form has no partial result to expose.
* The relation between these models and the compiled scanner, all possible
  HDU dispatches, future mutations of arbitrary headers and every warning
  or exceptional dependency state remains unproved. Coverage of the public
  workflows is empirical. Neither corpus coverage nor native dispatch
  counts estimate the fraction of users who will see a gain.

## Differential evidence

* [Python tests](../../../tests/test_fits_getheader.py) include 128 generated
  scalar examples, long strings, byte order and image widths, extension
  choices, edits between calls, ownership, repeated reads, foreign
  bindings, saved contexts, threads and failures. [Example tests](../../../tests/test_fits_exposure_inventory.py)
  cover order, zero exposure duration, duplicates and missing files.
  Native tests include every supported end position from card 6 and
  guards on computed sizes and array arguments.
* [One-byte experiment](screen.py) uses 19 choices at 2,726 positions
  across one primary, one table and one image layout. It compares
  pre-access and post-access states, individual values or exceptions,
  and warnings. All 9,163 admitted trials matched. The 42,631 declined
  cases are outside this direct comparison.
* [Installed sample files](installed.py) cover both positions in all
  51 FITS files bundled in the tested Astropy wheel. The 102 outcomes
  agreed, including 19 exceptions and four warnings. Rust handled 22
  primary headers, seven binary tables and two image extensions. The
  other 71 went through Astropy.
* [Sixteen installed suites](upstream.py) produced identical sorted test
  records with and without the scope on the test host. Each run had 933
  passes, 16 skips, three deselections and four warnings. The wrapped
  run saw six native reads and 28 delegated reads. Remote and huge-memory
  tests are excluded.
* [Real-file checks](field_check.py) cover both positions in the
  [29 pinned files](inputs.json) across HST, JWST, Legacy Surveys and
  SDSS. Each header was compared before reads, after every card value
  and comment, and after copy, edit and serialization. The [state checks](observations.py)
  include independent mutable storage. A separate [raw-card reader](inputs.py)
  derives the expected card order, physical images, COS associations and
  catalog schemas without importing either astronomy library.

## Reproduce

From the checkout after installing the release build with uv, run the
following. The last three commands need about 5.27 GB for public files
if the inputs are not already in the chosen folder.

```bash
study=docs/benchmarks/development370
export PYTHONPATH="$PWD/src:$PWD" PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
out=$(mktemp -d)
uv run --locked --no-sync python -B -m pytest -q tests/test_fits_getheader.py tests/test_fits_exposure_inventory.py tests/test_native_buffers.py
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -B "$study/screen.py"
uv run --locked --no-sync python -B "$study/installed.py"
for arm in stock scope; do
    uv run --locked --no-sync python -B "$study/upstream.py" "$arm" "$out/$arm.json"
done
cmp "$out/stock.json" "$out/scope.json"
uv run --locked --no-sync python -B "$study/inputs.py" "$out/files" --fetch > "$out/result.json"
cmp "$out/result.json" "$study/reference.json"
uv run --locked --no-sync python -B "$study/field_check.py" "$out/files"
```
