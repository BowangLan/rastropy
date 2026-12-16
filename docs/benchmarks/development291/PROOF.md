# FITS interpolation parity and open obligations

[Admission](../../../src/rastropy/wcs/_sample.py) · [Scope](../../../src/rastropy/wcs/_mapping.py)
· [Rust](../../../rust/src/wcs_sample.rs) · [Unit tests](../../../tests/test_wcs_sample.py)
· [Solver](prove.py) · [Differential exercise](qualify.py)

## Observable operation

The public entry is [reproject_interp](https://reproject.readthedocs.io/en/stable/api/reproject.reproject_interp.html).
Keep the original dispatcher, WCS validation, projection, loop over extra
image dimensions, output allocation, footprint generation and error
handling. This change only replaces the call to `map_coordinates`
inside [the interpolation core](https://github.com/astropy/reproject/blob/v0.21.0/reproject/interpolation/_core.py#L112-L151).
The [coordinate mapping contract](../development290/PROOF.md) applies
independently. A stored WCS result contains no science pixels.

The accelerated scope is opt-in and main-thread only. With
`reproject=True` it installs a temporary wrapper around the core's
local function binding, alongside the existing mapping wrappers. It
does not replace SciPy's public function. A saved alias after exit or
a call on another thread goes to the original implementation. A later
replacement of a scoped binding is preserved at teardown and reported
according to the existing scope rules. `interpolate=False` retains
the mapping-only configuration. Cache-only scopes are unchanged.

## Admitted calls

* Require the normal pinned environment, including Astropy 7.2.4,
  Reproject 0.21.0, NumPy 2.5.5, SciPy 1.18.1, Linux x86-64 and
  supported floating-point controls. Check source hashes, code,
  defaults and selected bindings. The source hashes restrict Python
  code, without authenticating an entire binary distribution.
* Exactly two positional arguments, ordinary aligned C-contiguous
  NumPy arrays and no dtype metadata. The image is two dimensional
  with both dimensions at least two. Allow either byte order of
  binary32 and binary64. The image may have at most 2²⁴ elements
  and at most sixteen per requested position. Each finite value has
  absolute magnitude at most 10¹⁰⁰. Allow one distinct quiet NaN
  bit pattern per image. Reject signaling NaNs, infinities and mixed
  NaN patterns before accepting any result.
* The coordinate array has shape `(2, N)` with the row plane first,
  native binary64 values and 4,096 ≤ N ≤ 16,777,216. A nonfinite
  position rejects the entire call. The output is a disjoint writable
  length-N array of native binary64, or native binary32 for binary32
  inputs. Native means the host's byte order.
* Use the exact Reproject call shape with a constant fill of positive
  canonical NaN, integer order 0 or 1 and a chunk limit of 2²⁸.
  The entire detector fits in one chunk. Other calls, including
  unsupported options, go to the original function. Dask processing
  uses a different binding.

## Formal results

[Seventeen solver checks](prove.py) require a satisfiable premise and
an unsatisfiable negation of each claim. The interval and integer
model checks the following properties.

1. On an axis of length `n`, clipping and subsequent constant-mode
   sampling admit `[-0.5, n-0.5)`. Within that interval the position
   equals a clamp to `[0, n-1]`. At exactly `n-0.5` the high-edge clip
   and final reset both leave the point alone. SciPy supplies the
   constant value. All points excluded from the single chunk are
   covered by the final reset.
2. The two linear tap indices, including the reflected upper tap,
   are in bounds. For nearest neighbor the argument before flooring
   is between `0.5` and `n-0.5`. Both bounds are representable and
   round-to-nearest is monotone, so the rounded argument still
   gives a valid index. The checks bound image addresses and both
   coordinate planes.
3. In the IEEE binary64 model, adding negative zero to positive zero
   in round-to-nearest gives positive zero. Copying the negative zero
   loses this property. A concrete witness at `2⁻⁵⁵` also shows that
   the final linear weight can differ from a directly used fraction.

These checks prove local properties of the stated mathematical models.
They do not model the complete program or establish that the emitted
machine instructions implement the models on every host.

## Numerical and state argument

The [Reproject array helper](https://github.com/astropy/reproject/blob/v0.21.0/reproject/_array_utils.py#L179-L270)
uses [SciPy's sampler](https://docs.scipy.org/doc/scipy/reference/generated/scipy.ndimage.map_coordinates.html)
with different output paths for native and swapped data. The Rust
loop reads each pixel from the original bytes with explicit endianness.

* For order zero the [SciPy loop](https://github.com/scipy/scipy/blob/e4e854eaa8f18d807cd3496028e257e36caa93cc/scipy/ndimage/src/ni_interpolation.c#L482-L608)
  adds even the single coefficient to a positive zero. A differential
  test caught the wrong sign when the prototype copied a negative zero
  directly. The Rust regression test checks the bit pattern.
* For linear interpolation compute the fractional offset `f`, then
  `a = 1 - f` and `b = 1 - a`, following the [spline weight calculation](https://github.com/scipy/scipy/blob/e4e854eaa8f18d807cd3496028e257e36caa93cc/scipy/ndimage/src/ni_splines.c#L7-L112).
  The column index changes fastest. Multiply each coefficient by its
  row weight, then by its column weight. Add the four terms in order
  starting at positive zero. Preserve [mirror extension](https://github.com/scipy/scipy/blob/e4e854eaa8f18d807cd3496028e257e36caa93cc/scipy/ndimage/src/ni_interpolation.c#L246-L253)
  at the last pixel even for a zero-weight neighbor. Multiplication
  by zero can still propagate a missing pixel.
* Swapped binary32 FITS data uses a binary32 intermediate in the
  reference chunk path. Round to binary32 before widening for a
  binary64 destination. Native inputs use the supplied output precision.
  The full Rust result is private until completion. Copy its values
  into the original output and return that same object. No scope
  retains the image or the temporary result.

Assume round-to-nearest, no fused arithmetic, ordinary NaN propagation
and conversions, the pinned upstream C algorithms, and no concurrent
mutation of inputs, outputs, function bindings or numeric controls.
The GIL stays held during the kernel. No claim covers hidden state
changes by user hooks, tracebacks and call stacks, floating-point
status flags, resource exhaustion or hostile array metadata. In
particular, NaN payload propagation and exact binary32 conversions
remain empirical across compiler and hardware combinations.

## Empirical evidence

The [seeded record](domain.json) covers 96 accelerated calls with
3,670,048 positions. Compare whole output digests, input digests,
output identity, warning absence, dispatch and restoration. Cases
include two-pixel axes, values adjacent to clipping and half-pixel
boundaries, narrow images, extreme magnitudes, negative zeros,
subnormals and missing pixels. The CI-only `--limits` option also
checks the upper position bound and both neighbors. It expects
delegation one position beyond the limit.

The [unit suite](../../../tests/test_wcs_sample.py) compares output
bytes directly, including NaNs. It exercises public data cubes with
mutated values, supplied buffers and default allocation. Declined
calls include overlaps, invalid shapes, unsupported orders, custom
types and incompatible buffers. Compare exceptions by class and
message and warnings by category and message. The [real guide](REPORT.md)
checks the original [observations](METHOD.md) with each arm. Hash
comparisons assume SHA-256 collision resistance. Finite testing
cannot establish universal numerical or state equivalence.

The [upstream replay](upstream.json) ran six unchanged Astropy and
Reproject test modules offline. It recorded 532 passed tests, 141
skips, 138 deselections and 25 warnings. The case and warning digests
match the original [stock run](../development285/tests-stock.json).
The sampler handled 408 calls in Rust and delegated 6,498. All 3,514
coordinate mappings in this particular suite delegated. These counts
describe test coverage only. They do not estimate user workload mix.
