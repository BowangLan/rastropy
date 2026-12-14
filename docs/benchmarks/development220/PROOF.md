# Combined ICRS input parity

The reference is the installed Astropy 7.2.4 with NumPy 2.5.5, CPython
3.12.16 and Linux x86-64. The production API remains Astropy-backed.
[Usage and domain](../../angle-parsing.md#combined-sky-positions) cover
the constructor and original-class scope. This file separates reasoning
about the algorithm from measured behavior. There is no general proof
of equivalence for the Python implementation or its dependencies.

## Conditional invariants

**Text and bounds.** The [Rust parser](../../../rust/src/angle_parse.rs)
checks the two-dimensional word buffer, dtype, native byte order,
C layout, pointer alignment, width, row count and checked byte length
before borrowing. It copies at most 1,000,000 × 32 × 4 bytes. All
inspection after releasing the GIL uses that owned snapshot. Each
successful row appends one pair in input order. Any rejected row discards
both partial columns. This requires well-formed initialized NumPy buffers,
stable backing storage and sufficient memory. Stride tricks presenting
out-of-bounds storage, native writes during copying and allocation
failures are excluded.

For compact names the first character is J followed by six or seven
longitude digits. A sign introduces six declination digits. An optional
decimal point and one or two additional digits belong to the seconds
field of either axis. The scratch buffer for each axis needs at most
twelve words including two inserted spaces. Unsigned integer accumulation
is checked. For a noncompact row the parser accepts a single blank between
two colon fields or five blanks separating six scalar components.
Every field must parse completely. Only trailing zero words in a Unicode
array are padding. Before conversion of Python lists and tuples, every
string must be an exact built-in string with no embedded NUL. The maximum
seconds numerator is 59,999,999 and the maximum denominator is 1,000,000.
Both fit in uint32. A separate sign preserves negative zero on declination.
Longitude must be nonnegative and within the unit's first cycle. Latitude
at either pole must have zero minutes and seconds.

**Arithmetic.** For ordinary decimal seconds the integer numerator and
denominator are represented exactly by binary64. With correctly rounded
decimal parsing and correctly rounded binary64 division to nearest, parsing
the decimal seconds and dividing those exact integers round the same
rational number. [The adapter](../../../src/rastropy/_coordinate_text.py)
uses the same sequence of divisions and additions as the reference,
applying the sign last. This argument assumes ordinary IEEE arithmetic,
the checked controls, no reassociation and ordinary NumPy loops. Those
assumptions and equivalence of all parser reductions have no machine proof.
An unrecognized grammar, unusual error policy or warning boundary delegates
the original batch before any scalar parser replay.

**Construction.** A validated one-argument input becomes two float64
coordinate columns for the original initializer. Astropy retains the
frame, representation, units, wrap and copy logic. Default copying
produces owned component data. The no-copy reference path can expose a
different view chain, so it is excluded. The local subclass preserves
its existing identity. The optional scope preserves the actual Astropy
class and works with older imports. These are distinct identity contracts.
The guarded version checks code and bindings, the angle grammar, array
layout, unit choice and runtime settings. A replacement during the
scope is detected at exit. Reflection can see the temporary wrappers.

**State.** In this reference version string collection makes 3N+2 more
unit normalizations per axis than numeric construction. For each axis the
adapter runs the genuine first and last scalar parser calls, each making
two normalization calls. It then makes 3N−2 additional calls through the
same unbounded normalization cache. Thus 4+(3N−2) equals 3N+2. The
call-count premise and final parser state are empirically checked. The
optimization assumes no other process-local changes to the unit registry,
classes, parser, graph or cache during the call. Callback order, all
intermediate parser references, allocation timing, private caches, signal
handling, warning source locations, exception traceback frames, thread
interleavings and floating-point history remain unproved.

## Recorded checks

* [332 focused tests](raw/focused.xml) cover arrays, lists and tuples,
  all three spellings, degree versus hour angle, exact poles, negative
  zero, invalid late rows, cache/lexer state, disabled execution, context
  isolation, mutation, formatting, pickle type, descriptor drift, benchmark
  fixtures and the exported buffer inventory. The first run had a
  [test implementation failure](raw/focus1.log) because the test called
  `tolist` on a Python list. The corrected test compares the actual
  strings and warning sequence. See [constructor tests](../../../tests/test_coordinate_text.py).
* The [generated experiment](differential.py) uses 156 batches, 51,246
  rows per mode and 468 comparisons against unmodified constructors. Each
  of the local and scoped modes recorded 102 native returns, 24 delegated
  returns and 30 delegated exceptions. Forced-reference mode recorded 126
  returns and 30 exceptions. Each mode produced six captured warnings.
  The tests check exact stored bytes, shapes, dtypes, flags, strides, base
  chains, units, frame/representation types, cache keys, normalization
  counts, selected PLY state, exception type, message and cause, warning
  type/message order, unchanged input and restoration. Instance key names
  are checked without claiming all attached objects compare equally.
  [Per-batch records](raw/differential.json) retain routes and counts.
  Setup initially used an invalid context-manager expression. A [first
  execution](raw/differential-first.log) subsequently exposed an erroneous
  expectation for a 24-degree value. The test now distinguishes it from a
  24-hour warning. Production code was unchanged.
* [Original](raw/plain.log) and [scoped](raw/scoped.log) runs of four
  installed Astropy modules each passed 616 tests with four expected
  failures and one remote name-resolution test deselected. Test identifiers,
  skip attributes and case outcomes match. Each process reported 37
  warnings. No large combined batch was accepted in these upstream tests,
  so this comparison exercises compatibility and restoration.
* The [Rust suite](raw/rust.log) passed 144 tests. A provisional package
  passed [960 numerical checks](raw/qualify.xml) before this release binary
  was added to the previous MAD qualification list. [Rebuilding from
  source](raw/rebuild.json) matched all 52 installed package payloads.
  Test counts across different suites overlap.

## Independent workflow checks

[The verifier](verify.py) reads full saved output arrays and validates
manifest metadata, shape, class, unit, byte digests and reported storage
flags. It reconstructs the query strings from the seed or the compressed
SDSS file. A fixed-offset Python decimal decoder recalculates every
coordinate. Although the input unit is hour angle, the public RA
attribute is in degrees. The locked factor is the binary64 number
immediately below 15. Both output fields agree byte for byte. The historical
key and correction are described in [the report](REPORT.md#output-labels).

For every match the verifier recomputes the angular distance using the
haversine formula and the dimensionless chord length. The bounds are
2 × 10⁻¹² degrees and 5 × 10⁻¹⁴ in chord length. For a query at declination
δ, any candidate closer than distance d must have declination within
[δ−d, δ+d], since a spherical path's length is at least its absolute
change in latitude. A separate sorted-declination scan exhausts this
band with an additional 10⁻¹⁰ degree margin. It requires exactly one
occurrence of the recorded index and rejects any other chord within
10⁻¹³ of the selected distance or closer. This is a finite-data
cross-check with numerical margins. It establishes no general tie policy.
The one-arcsecond membership test is recomputed independently.

For Galactic coordinates the verifier rotates unit vectors with the
matrix obtained by applying the pinned Astropy ICRS-to-Galactic transform
to the three Cartesian basis vectors. It checks the reconstructed vectors
within 10⁻¹³ per component and compares every latitude decision using
the rotated z component. This is a different calculation with the same
orientation constants, not independent astronomical calibration.

## Reproduction

After the [wheel setup](REPORT.md#reproduce), run the following from
the repository root. The [full-suite launcher](full.sh) additionally
uses the original local Lightkurve environment and Kepler fixture.
The [upstream driver](upstream.py) prints the exact test file hashes.

```sh
taskset -c 2 uv run --locked --offline --no-sync python -B "$o/upstream.py" plain
taskset -c 2 uv run --locked --offline --no-sync python -B "$o/upstream.py" scoped
taskset -c 2 uv run --locked --offline --no-sync python -B "$o/differential.py"
uv run --locked --offline --no-sync python -B -m pytest -q tests/test_coordinate_text*.py tests/test_angle*.py tests/test_native_buffers.py
cargo test --offline --locked
cargo clippy --offline --locked --all-targets -- -D warnings
```
