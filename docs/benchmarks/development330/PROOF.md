# Parity of solar coordinate operations

## Domain and assumptions

The [geometry contract](../../solar-geometry.md) gives the pinned dependencies,
layouts and floating-point controls. Assume valid buffers with no concurrent
writes, no mutation of conversion helpers, round to nearest with ties to even,
gradual underflow and no reassociation or contraction. The selected runtime
must propagate a quiet NaN unchanged when it is the only NaN bit pattern in
a row. This is a platform assumption. IEEE 754 alone does not guarantee
payload selection across arithmetic, trigonometric libraries and compilers.

## Proved properties of the model

[prove.py](prove.py) asks Z3 for counterexamples. It requires an unsatisfiable
result for each claim, including the negative-zero cases.

* Row i, column c starts at byte 8(3i + c). Every admissible component fits in
  the packed allocation and each such offset has a unique row and column.
* In an accepted exceptional triple, every exceptional word is a quiet NaN
  and the first one agrees in all 64 bits with every other one.
* For binary64 finite x, multiplying by +1 or −1 preserves x or flips its
  sign exactly. With either sign of a zero coefficient, adding its product
  to positive zero yields positive zero. Adding either signed zero to
  (positive zero + x) preserves every bit.

The matrix check finds the first nonzero entry of each row, requires its
magnitude to equal one, rejects any further nonzero entry and disallows a
reused column. Three distinct choices among three columns give a permutation.
Thus the finite row reduction in ERFA starts with positive zero, accumulates
only zeros before the chosen product and adds only zeros after it. The last
lemma permits replacing this by positive zero plus the chosen product. A
direct sign flip alone would give the wrong result for some signed zeros.

An accepted row containing any NaN must produce three NaNs, even when that
input has a zero coefficient. The general and specialized paths copy the
same validated word. For the inverse conversion only an entirely missing
triple skips both angles. A partially missing row with z equal to zero can
have a valid zero latitude. For the forward conversion a missing radius
occurs in every product, so the shortcut requires the propagation assumption
above. The separate-component norm reuses one validation only when both sets of inputs have
identical starting addresses and strides. It retains the sum order and
square root.

## Empirical checks and open obligations

* [Public rotation tests](../../../tests/test_geometry.py) compare all 48
  signed permutations with Astropy on all 4,096 triples of a 16-word
  alphabet, including signed zeros, subnormals, the finite limit and a
  negative quiet NaN. Tests replace the live x component while leaving the
  packed cache intact. Astropy and Rastropy must read the same cache.
* [Conversion and product tests](../../../tests/test_geometry_conversion.py)
  check missing payloads, units, layouts, ownership, aliasing, warnings,
  changed state and restoration. A bad final row, mixed NaN words, infinity,
  signaling NaNs, oversized values or unsupported layouts must let Astropy
  handle the original call. Compare observable exceptions when raised.
  Private output buffers may contain partial results on decline. The public
  call discards them. [Origin shifts](../development310/PROOF.md) still use
  the individual live components.
* [Limit checks](limits.py) compare the two public methods at 67,108,863,
  67,108,864 and 67,108,865 positions. A read-only packed array includes
  signed zeros, a quiet NaN and sparse finite sentinels. The test hashes
  every output byte. Rotation delegates above the limit. Packed norms
  now use ERFA at all sizes following the [initial measurement](INITIAL.md). The
  largest transform allocates just over 1.5 GiB for its output.
* [Rust tests](../../../rust/src/geometry.rs) check the permutation classifier,
  including near-zero tilts, and compare against the full reduction.
  [Upstream tests](../development279/upstream.py) compare 632 test outcomes
  and warning records under the two bindings. Many upstream inputs are
  small and exercise delegation. The [benchmark](METHOD.md) checks dispatch
  on actual solar data and compares every measured output with stock.

The model does not verify compiled code, arbitrary subclasses, ERFA, libm,
unit registries or the complete SunPy example. Equality of hashes is
empirical evidence for the observed arrays. It cannot establish correctness
for unseen inputs or transfer a timing result to another machine.

## Reproduce from the repository root

```sh
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python docs/benchmarks/development330/prove.py
uv run --locked --python 3.12 python -m pytest -q tests/test_geometry.py tests/test_geometry_conversion.py tests/test_geometry_limits.py tests/test_cartesian_translation.py tests/test_native_buffers.py
uv run --locked --python 3.12 python docs/benchmarks/development330/limits.py
PYTHONPATH="$PWD" uv run --locked --python 3.12 python -B docs/benchmarks/development279/upstream.py
```
