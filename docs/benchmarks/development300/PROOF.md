# Conditions for equivalent spectral moments

The [Rust kernel](../../../rust/src/cube_moments.rs) reduces planes of
IEEE binary32 or binary64 values. The [Python scope](../../../src/rastropy/_cube_moments.py)
sits inside the public `SpectralCube.moment` method. Compare the
[reference algorithms](https://github.com/radio-astro-tools/spectral-cube/blob/1882ac2addaf2786b800654b0c319eb268be82db/spectral_cube/_moments.py),
[mask operations](https://github.com/radio-astro-tools/spectral-cube/blob/1882ac2addaf2786b800654b0c319eb268be82db/spectral_cube/masks.py)
and [public call and pixel centers](https://github.com/radio-astro-tools/spectral-cube/blob/1882ac2addaf2786b800654b0c319eb268be82db/spectral_cube/spectral_cube.py).
The [locked environment](../development264/radio/uv.lock) and recorded
source hashes specify the implementation used.

## Domain

* Use spectral-cube 0.7.0, Astropy 7.2.4 and NumPy 2.5.5 on Linux
  x86-64, nearest-even rounding, masked FP exceptions, gradual underflow,
  normal NumPy error settings or `invalid="ignore"` as in linewidth
  calculation, and the default 8192-element NumPy buffer. The scope
  verifies the format, version, selected source files and method bindings.
  It assumes ordinary installations, correct array memory bounds, no
  other writers or concurrent hook changes, no in-call registry changes
  and sufficient resources. Use a synchronous main-thread scope.
* Exact `SpectralCube` and `LazyMask` with the standard finite-value
  function over the same data. Separate views must have the same pointer,
  dtype, strides and shape. Nonfinite values are masked. Signaling NaNs
  decline. Dask, custom masks, different validity data, subclasses,
  nonstandard methods and unsupported progress displays use the original.
* Use integer orders 0, 1 or 2 on axis 0. The automatic selector stays
  in the original library. Each of 2–4096 channels contains at most
  4,194,304 positions, at least two rows and two columns. Total size is
  capped at 268,435,456 voxels. Support contiguous rows and increasing
  planes in either byte order. A strided cut must fit in 16,777,216
  voxels for a contiguous copy. Otherwise the contiguous byte view is
  borrowed under the GIL. For cube or slice methods preserve the
  reference's memory-mapped temporary-file path whenever `_is_huge` is
  true. The line-of-sight method does not use these filled files.
* Require channel width `s` from the original calculation as an exact
  NumPy float64 in [2⁻³², 2³²]. Use the original broadcast vector of
  channel offsets `z`. No constant-spacing approximation is made. Except
  for zero, magnitudes must lie in [2⁻³², 2⁴⁵]. Accept all finite
  binary32 intensities. Nonzero finite binary64 intensities need
  magnitudes in [2⁻¹²⁰, 2¹²⁰]. The second moment also requires a finite
  centroid of magnitude zero or in [2⁻¹⁰⁰, 2⁵⁰].

## Proved arithmetic statements

[prove.py](prove.py) uses satisfiable domains and requires the negation
of each claim to be unsatisfiable in Z3. It proves properties of the
models below. It does not verify the compiled Rust or the Python interpreter.

1. The byte index for channel `k` and linear position `p` is
   `(k * pixels + p) * itemsize`. The end of its item lies within the
   buffer and at most 2³¹ bytes from the start. Indexing uses 64-bit
   `usize` on the admitted host. Every position has a unique
   quotient and remainder for division by 16. A partial final tile
   cannot read a sample from a neighboring plane.
2. Start the compacted count at zero. If at most `i` entries were
   accepted before channel `i`, the updated count is at most `i + 1`
   and at most 4096. Appending a valid sample assigns an index larger
   than every earlier one. The pairwise split produces strictly shorter
   nonempty children with the left length divisible by eight. The
   eight-lane body and final scalar tail stay within each leaf.
3. Z3 checks enclosing exponent arithmetic for both associations of
   the products, the centered square and the divisions. An exact
   rational check bounds `(1 + 2⁻⁵³)⁴⁰⁹⁶` by two. The connection between
   these models and IEEE operations is the following manual argument.

For a normal, nonzero term in [2ᵃ, 2ᵇ] in absolute value, each stored
binary64 value is an integer multiple of 2ᵃ⁻⁵². Adding two multiples
gives another multiple before rounding. If the spacing around the sum
is coarser, rounding keeps it on that grid. If finer, the sum is
already representable. Cancellation can therefore yield zero or a
magnitude at least 2ᵃ⁻⁵². At most 4096 terms and the growth bound above
give an upper magnitude bound of 2ᵇ⁺¹³ even for a long chain. The
induction stays within the normal exponent range.

| Nonzero quantity | Minimum power of two | Maximum power of two |
|---|---:|---:|
| Intensity times width | −181 | 160 |
| First-moment term | −213 | 205 |
| Weight sum | −233 | 173 |
| Numerator of the mean | −265 | 218 |
| Centered offset for admitted second moments | −152 | 51 |
| Second-moment term | −485 | 262 |
| Numerator of the variance | −537 | 275 |

The offset bound uses the common grid of the two stored inputs. Even
the quotient bounds 2⁻⁷¹⁰ to 2⁵⁰⁸ for the nonzero variance magnitude
stay within normal binary64. Zero weights in an actual division cause
a return to the original algorithm for the entire calculation. It
performs its own NumPy division at the original warning site. An empty
ray has no such division.

## Conditional equivalence of the reductions

Treat a channel sample as `x`, its weight as `w = x * s` and the
centroid relative to the first channel as `m`. Each multiplication and
addition is rounded separately, with no fused multiply-add. A binary32
input converts exactly to binary64 before multiplication by the NumPy
float64 scale or offset. The original outer method applies absolute
spectral offsets and the final units and constructs the Projection,
WCS, mask, metadata and header.

* **Cube** uses `w * z` and `w * ((z - m) ** 2)`. With the admitted
  layout the spectral axis is not the fast axis. NumPy reduces it in
  increasing channel order. The initial sum is positive zero. Replacing
  an excluded value with a zero contribution and skipping the addition
  give the same accumulated bits here. Under nearest-even rounding
  exact cancellation produces positive zero and no nonzero term
  underflows. All-excluded integrated intensities become NaN.
* **Slice** multiplies the intensity by the offset or squared offset
  before multiplying by the width. It also sums weights in channel
  order. Substituting the cube association can change the answer.
  The zero-order method records whether any finite value was seen.
* **Ray** compacts finite samples in spectral order, even across
  masked gaps. The compacted weights and corresponding offsets stay
  paired. The existing Rust pairwise sum follows the pinned NumPy
  contiguous sum tree, including the initial zero, eight accumulation
  lanes, scalar tail and split at an eight-element boundary. An empty
  ray keeps the initial NaN for all orders. The different addition tree
  can yield a different result from cube or slice even on one machine.

The original pixel functions populate the per-cube caches in their
reference order. The mask's WCS check still runs. An unchanged validated
WCS remains on its whitelist. Further pure finite-mask checks do not
change that set. This argument requires the same unmodified data, WCS
and helpers throughout a call. A fresh owning plane is returned every
time. No science data or computed moment is cached across calls. On
exit the context resets the owner token and restores each binding still
owned by that scope.

## What remains empirical

[Kernel tests](../../../tests/test_cube_numeric.py) compare exact bytes
at channel counts from 2 to 4096, both byte orders, pairwise boundaries,
partial tiles, missing and infinite values, zeros and rejected buffers.
For a five-channel spectrum, enumerate all 3,125 sequences over
{−1, −0, +0, +1, NaN}. At the chosen widths and offsets the test
packs accepted spectra together and compares the output bytes against
NumPy. It inserts each rejected sequence separately among valid neighbors
and requires a fallback. Repeat for both precisions, byte orders, the
three orders and all three strategies. This fully covers that finite
alphabet at those coordinates. Separate cases probe the smallest
binary32 subnormal, intensity, offset, width and centroid limits.
[Public method tests](../../../tests/test_cube_moments.py) exercise
all selectors, negative spectral increments, cutouts, repeated calls,
output mutation, errors, disabled scopes, linewidths and cache and WCS
state. A mismatched mask WCS must raise the same exception with the
same arguments and leave the same cache entries. Restoring the original
WCS on that cube must then give two successful native calls.
[Upstream tests](upstream.py) compare individual setup, call and
teardown outcomes across the installed moment, mask and projection
modules. Locally, each arm gave 401 passes and five expected failures.
The scoped run dispatched 41 reductions to Rust. A passing delegated
case supplies no evidence about native arithmetic.

Behavior of arbitrary third-party objects, unobserved private
state, thread interleavings, warning stacks, allocation failures, arbitrary
NumPy builds and cross-host bitwise equivalence remain open. The
[observed products](REPORT.md) establish empirical comparisons only.
The original ESA map selection and calibration are still unverified.
