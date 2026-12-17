# What the cutout and centroid code preserves

## Domain and assumptions

The reference is [Astropy 7.2.4](https://github.com/astropy/astropy/blob/v7.2.4/astropy/nddata/utils.py).
Use the original NumPy functions and the installed Astropy module
whose SHA-256 digest the [geometry shim](../../../src/rastropy/nddata/utils.py)
checks. The native routines require the checked Linux x86-64 floating-point
environment, nearest-even rounding, gradual underflow and masked traps.

* Large shape is a pair of ordinary positive Python integers. Small
  shape is a tuple of Python, int32 or int64 integers, or a two-element
  native int64 vector. Lengths are at most 2³⁰. Position is a tuple in
  array-axis order with Python int or float, NumPy int32, int64 or
  float64 elements. Magnitudes are at most 2³⁰. Modes are `partial`,
  `strict` and `trim`. Rounding callbacks are the original `np.ceil`,
  `np.floor`, `np.round` or `np.rint`. Unsupported geometry, empty
  intersections and strict-mode failures take the original path.
* The optional catalog route uses [Photutils 3.1.1](https://github.com/astropy/photutils/blob/3.1.1/photutils/centroids/core.py)
  and NumPy 2.5.5. The [adapter](../../../src/rastropy/nddata/_centroid.py)
  checks six source files, selected live function bindings, the standard
  `centroid_com` callback, the default NumPy error policy and a reduction
  buffer of at least 8,192 elements. Use the original three positional
  parameters or equivalent named arguments. Supported optional arguments
  are `box_size`, `mask`, `footprint`, `centroid_func=centroid_com`
  and `error=None`. Additional positional arguments can produce a
  deprecation warning and delegate.
* The image is a plain, aligned, C-contiguous, native float32 or float64
  matrix. Coordinates are in bounds, finite and of equal lengths from
  one to 4,194,304. The adapter admits plain native float64, int32 and
  int64 vectors, also scalar arrays and one-dimensional views. It
  normalizes simple numeric scalars, lists and tuples of these types
  and ordinary Python int and float through NumPy. The timed revision
  accepts contiguous vectors. The later broadening uses the same Rust.
* Use an odd positive Python integer or pair for the box, or a plain
  2D boolean footprint, possibly even or rectangular, which takes
  precedence. Each stamp has at most 4,096 pixels before clipping.
  The image mask, if supplied, is boolean and has the image shape.
  Both boolean inputs are C contiguous and aligned. Read bytes through
  unsigned views to handle noncanonical true values without reinterpreting
  arbitrary bytes as Rust booleans. An included pixel must be zero or
  have magnitude between 10⁻¹¹⁰ and 10¹⁰⁰. Masked values can be nonfinite.
* Assume ordinary immutable library code, no user hooks, no mutation of
  source buffers during a call, valid NumPy storage, enough memory and
  synchronous scope use on the main thread. A scope can temporarily change
  module attributes. Other threads use the reference implementation.
  Nested entry leaves an active scope intact. An earlier imported function
  can bypass a hook. Profiling, introspection of transient bindings, signal
  handlers, status flags, arbitrary monkeypatches and resource exhaustion
  are outside the equivalence claim.

## Machine-checked claims

[prove.py](prove.py) asserts a satisfiable domain and asks Z3 to refute
each negated property. These are statements about the formulas. They do
not verify the generated extension or model the entire Python interpreter.

1. Let `s` be the rounded lower edge, `k` the requested width and `n`
   the available length. For positive sizes, the overlap is nonempty
   exactly when `s+k > 0` and `s < n`. The intersection is
   `[max(0,s), min(s+k,n))`. Subtracting `s` gives the matching footprint
   interval. Subtracting the clipped lower edge gives the trim interval.
   Both lengths agree. Strict success requires the whole interval to fit.
   With the stated bounds, signed 64-bit addition and subtraction suffice.
2. The 2D result is the Cartesian product of these intervals. The checked
   row-major index lies inside the image and its upper bound is 2⁶⁰.
   The mask uses the identical image index. Adding the clipped offset
   to the relative row and column gives the footprint indices by (1).
3. For a visible square of side 3, 5, 7, 9 or 11, its area is between
   9 and 121 and leaves one element after complete groups of eight.
   The quotient and remainder of each preceding index identify exactly
   one group and lane. For longer reductions the split is a positive
   multiple of eight at or below half and both pieces shrink. Three
   scratch regions of the actual area are disjoint and fit the allocation.

## Connecting these claims to the code

The [Rust routines](../../../rust/src/cutouts.rs) use the rounded value
of `position - 0.5 * width`. Integer conversion and halving of the widths
are exact in the domain. The subtraction must round like NumPy. For a tie,
truncating toward zero and retaining an even truncated integer gives
nearest-even, otherwise the nearest integer away from zero handles the
tie. The interval proof starts after rounding. Tests compare both neighbors
of half-pixel positions. Native success returns the same two pairs of
Python slices. Astropy still performs the copying, in-place addition,
padding, coordinate conversion, lazy property updates and WCS adjustment.

Photutils computes relative coordinates in the clipped image. For each
included pixel of value `v`, the three sequences are `v`, `column * v`
and `row * v`. Excluded pixels contribute positive zero. Float32
converts exactly to binary64. Use row-major order and the
[NumPy reduction tree](https://github.com/numpy/numpy/blob/v2.5.5/numpy/_core/src/umath/loops_utils.h.src).
For small unmasked squares the three sums share a traversal, preserving
eight lanes and the final separate term. For all other windows the
general reducer uses the same ordered terms. The final positive zero
addition accounts for the reduction identity. If the absolute total is
below 10⁻³⁰, return a pair of NaNs. Otherwise divide the moments by the
total and add the clipped image origin in x, y order. The public results
are two disjoint strided views of one owning, writable binary64 matrix.

In the declared magnitude range all finite samples are integer multiples
of 2⁻⁴²⁰. So are their integer products and rounded partial sums. Nonzero
partial sums thus stay normal even after cancellation. Fewer than 2¹³
terms with weights below 2¹³ give ample exponent headroom even with
rounding. The denominator cutoff bounds the quotient. These numerical
bounds and the mapping from operations to source have been reviewed
by inspection. Equal rounding, no contraction and NumPy's choice of
reduction order on strided windows are empirical obligations. A different
compiled loop could invalidate bitwise agreement.

## Evidence and limits

The [geometry tests](../../../tests/test_cutouts.py) compare slice
endpoint types, exceptions, overlap ordering, callbacks, aliases,
independent and shared storage, mutations, padding and WCS state.
The [centroid tests](../../../tests/test_photutils_centroids.py)
compare exact output bytes, strides and ownership, pre/post input state,
warnings, exception arguments, aliases, threading and hook restoration.
A complete mask or an unmasked nonfinite value, including late in a
catalog, discards the entire native calculation before the original
routine runs. This keeps its warning sequence and first failure.

The [additional probes](check_pixels.py) compare all 4,096 admitted
reduction lengths in one-row windows and 10,280 random or boundary
positions. This covers lengths, not all combinations of shapes,
pixel values or alignments. The [installed test replay](upstream.py)
observed 430 passes per arm. On the timed adapter, 230 overlap calls
used Rust and all 46 centroid calls delegated. After expanding the
position types the counts were 225 native overlaps, five native
centroid batches and 41 delegated centroid calls. A delegated pass
offers no evidence for Rust arithmetic. The [observed measurements](REPORT.md)
cover a fixed detector and cadence sequence. Equality of warning stack
locations, arbitrary private state, unrelated dependency builds and all
floating-point inputs remains open.
