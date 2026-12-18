# What the FFT reuse checks establish

The reference is the installed Astropy 7.2.4 `convolve_fft` using
NumPy 2.5.5. Compare calls **on the same host**. The target is identical
returned values, backing arrays, warnings, input state and specified
failures. The evidence below covers parts of this contract at different
levels. There is no general proof of FFT accuracy or whole-program parity.

## Conditions for reuse

The [scope](../../../src/rastropy/convolution/_planes.py) checks versions,
the installed convolution source digest and selected function identities.
It requires the main thread, Linux x86-64, supported rounding and exception
controls, default NumPy error policy, no error callback and no Python
tracer or profiler. The scope changes two Rastropy exports and yields its
callback. Previously bound Astropy functions keep their identities.

* Image and kernel must be nonempty ordinary C-contiguous 2D float32
  or float64 arrays without dtype metadata. Either byte order is valid.
  A `Gaussian2DKernel` is checked through its current array. The kernel
  has at most 262,144 coefficients, each finite and in [0, 10⁶].
  Astropy must accept normalization. At most 2²² padded cells are allowed.
* Default zero fill, interpolation, padding, normalization, complex128
  transforms and threshold are required. `crop` and `preserve_nan` may
  be Python booleans. An optional mask must be an ordinary C-contiguous
  Boolean array with the image shape. Unrecognized calls go to Astropy,
  including custom transforms and invalid signatures.
* The [native packer](../../../rust/src/fft_planes.rs) reads bytes,
  including unaligned data, and rejects signaling NaNs and finite float64
  magnitudes at or above 2¹²⁸. Infinities, quiet NaNs and masked pixels
  are missing. A changed missing flag at even one position rules out a hit.
  A declined pack returns to reference preparation for this image.

## Why the saved arrays suffice

1. **Preparation.** On a miss Astropy computes the actual result. A
   forwarding function calls NumPy's original FFT. Its second result is
   the normalized, shifted kernel spectrum. At the third call, save the
   missing flags from the weight input and retain the array that Astropy
   updates in place with real smoothed weights. Retain a record only
   after successful preparation with the expected calls and shapes.
2. **Kernel.** Exact image dimensions and the kernel's dimensions, dtype
   string and raw bytes must match the record. This includes signed zero.
   That fixes the padded shape, kernel normalization and shift under
   the same deterministic implementation. The cached spectrum is then
   identical to a recomputed spectrum. Image values are never cached.
3. **Weights.** The weight input is one outside the image and one minus
   the missing flag inside. Matching all flags under the same padding
   and kernel fixes both the input and subsequent transformed weights.
   A change from a masked value to a NaN at the same position need
   not invalidate the weights.
4. **New image.** Start with fresh complex zeros. Copy each valid sample
   to the centered real component. Widening finite float32 to float64
   is exact under the required controls. For an unmasked image with a
   previously clear mask, a full exponent scan precedes conversion.
   Otherwise every sample and flag is checked. The imaginary components,
   missing values and exterior remain positive zero.
5. **Output.** Use the original forward transform, multiply by the
   spectrum, check for NaNs, multiply in place by one, inverse transform
   and divide by the saved weights in Astropy's order. Set cells below
   ten complex128 epsilons to zero, then restore requested NaNs, then
   select the real cropped or padded view. A user mutation of the
   returned array cannot affect the saved spectrum or weights.
6. **Lifetime.** Retain at most one entry. On exit clear it, invalidate
   the owner even for a copied context and restore exports still owned
   by this scope. Exceptions also run cleanup. Retained callbacks
   delegate outside their live owner context.

This argument assumes an unchanged installation, deterministic math
libraries and padding choices, valid array storage, successful allocation
and no concurrent mutation or reentrant hooks. It depends on equivalent
casting, NumPy's handling of invalid values and no observable warning
from the omitted repeated kernel and weight work. It does not establish
those assumptions for arbitrary binaries or all floating-point inputs.
Low-level status flags, allocator behavior, traceback frames, concurrent
patches and object identity of the wrapper are outside the claim.

## Proved properties and empirical tests

[Thirteen Z3 checks](prove.py) exclude counterexamples to the modeled
integer centering, offset and distinct-cell formulas, IEEE word
classification, maximum and mask reductions, and weight-input equality.
For example, the start on an axis is `padded // 2 - length // 2` and
the exclusive end is exactly that start plus the length, including for
odd sizes. These checks prove the formulas under their stated bounds.
They do not verify compiled Rust, Python dispatch, the FFT or a numerical
error bound.

* [Differential tests](../../../tests/test_fft_planes.py) exercise
  shape and dtype boundaries, odd and even kernels, changing pixels,
  invalid values, read-only inputs, output mutation, mask and kernel
  changes, altered runtime state, callbacks, warnings and exceptions.
  [Native buffer tests](../../../tests/test_native_buffers.py) separately
  cover the exported binding.
* The [installed Astropy suite comparison](upstream.py) matched all
  2,193 setup, call and teardown outcomes across 731 tests in three
  modules. The [record](upstream.json) shows 37 preparations and only
  **one reuse**. The suite mainly tests compatibility and fallback.
* The [full-cube audit](audit.py) compares the image, kernel, warnings,
  result and padded complex backing array for every valid channel,
  including shapes, strides, flags, dtypes and bytes. The [local record](audit.json)
  covers one preparation and **380 reuses**.
* The [timing worker](run.py) checks each visit against the stock warmup
  before accepting it. The [archive verifier](verify.py) checks the
  [pinned records](pins.json), source identities, schedule and saved
  observations. It rejects 72 deliberately corrupted records. A saved
  reference digest and success flag are evidence of the worker checks.
  They cannot independently replay every in-memory state transition.

## Why two stock FITS hashes are valid here

Separate [stock-only runs](https://github.com/BowangLan/rastropy/actions/runs/50219052484)
produced the same [hosted record](hosted.json). Relative to the
[local stock file](stock-local.json), four of 10,125,000 float32 pixels
differ by one representable step. The largest absolute difference is
about 7.28 × 10⁻¹² K. The cause has not been isolated.

| Channel | Row | Column | Local uint32 bits | Hosted uint32 bits |
|---:|---:|---:|---:|---:|
| 89 | 21 | 89 | 3099250060 | 3099250059 |
| 270 | 141 | 76 | 915249383 | 915249384 |
| 272 | 78 | 75 | 3070415300 | 3070415299 |
| 277 | 113 | 109 | 915703049 | 915703048 |

Coordinates start at zero. The [diagnostic](reference.py) compares
integer sums and index-weighted sums for groups of 1,500 words. For
one change in a group, the difference of weighted sums divided by the
difference of sums gives the candidate index. This alone cannot exclude
multiple changes. Applying the four candidate edits recovers the
other full data and FITS SHA-256 digests, including header and padding.
The verifier can reconstruct both products from either observed file
and checks the centered cuts. This relies on SHA-256 collision resistance.

The 32-channel cut contains none of these pixels. The 225-channel cut
contains the last three. The initial full run matched the hosted
diagnostic and the revised full run matched local stock. Within each
job **every arm matched that job's stock file exactly**. No tolerance
or cross-host substitution was used to accept a timing.
