# Missing-sample interpolation contract

The observable reference is the unmodified
[Astropy 7.2.4 helper](https://github.com/astropy/astropy/blob/v7.2.4/astropy/convolution/convolve.py)
with its bound direct callback. Its [C loop](https://github.com/astropy/astropy/blob/v7.2.4/astropy/convolution/src/convolve.c)
computes values for the whole array. The helper copies back only entries
whose original value is NaN. The optimization changes which centers the
convolution visits. It preserves the order of operations within a center.

## Preconditions

See [dispatch bounds](../../convolution.md#interpolating-missing-pixels),
[Python admission](../../../src/rastropy/convolution/_interpolate.py)
and [Rust](../../../rust/src/interpolate.rs). Assume valid NumPy buffers
whose metadata describe their storage, stable inputs and configuration
for the duration of a call, unmodified Astropy and NumPy internals and
sufficient memory. No foreign writers may change arrays during a read.
A normal ndarray copy is C contiguous and independent of the input.
The call uses the standard direct callback and an ordinary odd kernel.
The supported float environment masks exceptions and uses gradual
underflow and round-to-nearest. Eligibility checks delegate other
NumPy error policies. Native work limits bound the number of selected
positions and kernel visits per call.

## Why sparse evaluation is sufficient

1. Let M be the original NaN sites and E the union of M and any supplied
   mask. The reference removes E from its neighbor sums, while the final
   write set is M. When the mask adds sites the implementation reads
   from a private copy, retaining NaN payloads and setting extra sites
   to NaN. This matters for signaling float32 NaNs. Astropy's conversion
   to double occurs before masking and can warn. The native guard
   declines these values. The original array remains available to
   select only M from the computed patch.
2. The unsigned magnitude bits of a finite value increase monotonically
   with absolute value. Blocks whose maximum is at most the working
   limit contain no NaNs. Inspect other blocks individually and decline
   on infinity, excessive magnitude or signaling NaN. Each admitted
   gap occurs in exactly one block and is appended once in array order.
3. A finite, nonnegative kernel with total weight above the normalization
   threshold and finite or missing samples cannot produce a NaN by
   signed cancellation. Its nonzero weights are no smaller than 10⁻¹⁰⁰.
   At most 2²⁰ terms of magnitude roughly bounded by 10³⁰ × 10¹⁰⁰
   cannot overflow binary64. A positive weighted average remains within
   the binary32 range for these data, allowing ample margin for rounding.
   This argument concerns finite range. The last bits still depend on
   identical products, sums, division, casts, compiler flags and handling
   of subnormals. Admission leaves a margin of 10⁻⁶ above 0.01 for the
   kernel normalization test and limits the zero tolerance to 10⁻⁴.
4. Embed spectra and images in the trailing axes of a volume. For each
   kernel coordinate j on an axis, the requested sample is at
   `center - half_width + j`. Map it by fill, endpoint clamping or
   Euclidean remainder. With no boundary padding, a window crossing
   an edge has the original zero output. Traverse the window in C
   order and traverse kernel entries in reverse. Contiguous interior
   rows read the corresponding slice. This order handles asymmetric
   filters. At every finite sample, multiply its binary64 value by
   the current weight, add that product to the numerator and add
   the weight to the denominator. Skip NaNs. With identical operands
   and scalar rounding at each step, induction gives the same sums.
5. A zero denominator at a finite, unmasked center would return that
   finite center. Such a site cannot trigger the reference warning.
   A zero denominator at an effective gap would leave a NaN, even if
   it was masked only for this call. Decline any such patch in full.
   Astropy then handles its own normalization, gap warnings, error
   filters, exception messages and casting. No partial output escapes.
   Uncovered sites caused both untrimmed Palomar images to take this
   branch. Passing a different callback also delegates, preserving
   side effects, including the no-NaN early return.
6. Patch only the original missing sites of a fresh copy. No output
   contributes to any subsequent sum. All other bits, including signed
   zeros and finite masked samples, are copied unchanged. Dispatch
   recording is an optional Rastropy diagnostic and adds no global
   class or registry modifications.

## Proven formulas

[The solver script](proof.py) requires satisfiable preconditions before
checking the negation of each claim. [All 93 checks](raw/proof.json)
returned unsatisfiable in Z3 4.15.4.

| Cases | Mathematical scope |
|---:|---|
| 10 | Binary32 and binary64 finite magnitude, quiet NaN detection, disjointness, nonfinite decline and the induction step for a block maximum |
| 8 | Per-axis integer bounds, padding tests, interior validity, clamping and wrapping |
| 8 | Reversed 1D–3D weight indices, row and plane strides, flattened addresses and their inverse |
| 64 | Every nonempty possible length of a 64-sample block, including the tail |
| 3 | Mask membership, final write set and equality after one common abstract accumulation step |

These proofs cover expressions. They assume the layout and index bounds
passed to the formulas. The abstract step assumes equal operands and the
same operation. It cannot establish that the Rust and C compilers
choose the same instructions. End-to-end equivalence, memory safety of
the upstream FFI and compiler behavior have no machine-checked proof here.

## Empirical checks

* [Differential tests](../../../tests/test_interpolate.py) check byte
  equality, strides, ownership, input snapshots, mask and quantity
  behavior, callback mutation, import identity, warning and exception
  categories and messages. They cover read-only, unaligned, strided,
  non-native-endian and oversize cases, with 200 generated examples.
  A regression verifies the signaling-NaN cast warning even under a mask.
* [Native tests](../../../rust/src/interpolate.rs) exercise alignment
  assumptions through [Python buffer probes](../../../tests/test_native_buffers.py),
  index bounds, multiple wrapping periods, every boundary in a
  131-element gap scan and disjoint read/write behavior.
* [Independent reconstruction](oracle.py) reads the exact FITS bytes
  using fixed offsets for the published files only. It computes the
  overscan corrections and Gaussian weights using NumPy, then applies
  each kernel tap across all missing sites at once. Its complete results
  and the separate stock and wheel workers must agree. The cube
  comparison checks both implementations directly. The six-frame
  outlier mask is a test construction, with no claim of optimal
  scientific selection.
* SHA-256 comparisons assume collision resistance. The supplied evidence
  cannot determine equivalence on all future builds, all possible kernel
  and data combinations, exceptional warning filters, object identity
  of Python functions, tracebacks, memory exhaustion, concurrent mutation
  or hidden process state. No inference about user frequency follows.

## Finite enumeration and one-dimensional data

These checks were added after the timing plan was fixed. Neither affects
the timing criteria. They run against the same installed native binary.

[The finite test](finite.py) takes the Cartesian product of the following
sets. Both positions and repetitions matter in each triple.

* Binary32 and binary64 spectra, length three, with each entry in
  {−2, −0, 3, quiet NaN}.
* All eight three-element Boolean masks and all 27 three-tap binary64
  kernels with entries in {0, 1, 3}.
* Constant fill 1.25, endpoint extension, wrap and no padding.

This gives 2 × 64 × 8 × 27 × 4 = 110,592 cases. The finite oracle
represents samples in units of a quarter. A missing center contributes
no weight. Its two original endpoint neighbors, when present, use
the reversed outer tap weights. For endpoint quarter counts a and b
and effective weights u and v, the result is the rational number
`(au + bv) / (4(u + v))` when u + v is positive. The small products
and sums are exactly representable in binary64. The oracle converts
the rational quotient to a Python float and then packs to the target
dtype, assuming correct rounding. It independently handles edge zeros,
coverage of masked sites, all-zero kernels and the no-gap early return.
It compares all output bytes and flags, absence of aliasing, writes to
the returned array, unchanged arguments, exception type and text and
warning category and text. Exact diagnostic strings come from the
stock call. [Recorded counts](raw/finite.json) include every branch.

[The spectrum check](spectrum.py) reads the SDSS file identified in
[the Specutils example](https://docs.astropy.org/projects/specutils/en/stable/).
It independently checks the stored flux and flag bytes at fixed offsets.
Each nonempty bit plane in either flag column produces a separate
constructed gap pattern. The original big-endian float32 outputs are
checked against both Astropy and a scalar Python calculation with the
same kernel. [Results](raw/spectrum.json) include the number of gaps
and unresolved values for each plane. No scientific recommendation to
replace flagged measurements follows from these tests.

Enumeration establishes the observed behavior on the listed finite
inputs under the recorded build and assumptions. It provides no
general result for continuous parameter ranges, arbitrary NaN payloads,
other architectures or differently compiled implementations.
