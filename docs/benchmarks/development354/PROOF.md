# Image display parity

[Scope](../../../src/rastropy/_image_rendering.py) ·
[Rust kernels](../../../rust/src/display.rs) ·
[Tests](../../../tests/test_image_rendering.py) ·
[Timing protocol](METHOD.md)

## Supported operations and assumptions

The opt-in `accelerate_image_rendering()` context wraps
[Astropy ImageNormalize](https://github.com/astropy/astropy/blob/v7.2.4/astropy/visualization/mpl_normalize.py)
and [Matplotlib Colormap](https://github.com/matplotlib/matplotlib/blob/d3ca9172e392048ec242b90e8423e88d1a3000b2/lib/matplotlib/colors.py#L763-L850).
It can affect other plots in the same context. Use a single main
thread with exclusive access to the arrays, normalization object
and colormap. No images, labels or palettes are cached between draws.

The guards require Astropy 7.2.4, Matplotlib 3.11.2 and NumPy 2.4.6
or 2.5.5, original source hashes and live bindings, standard NumPy
error handling and supported x86-64 Linux floating-point control words.
The measurements used CPython 3.12.16 and NumPy 2.5.5. We also
repeated the 100 differential cases and the independent detector
checks with NumPy 2.4.6. Assume real NumPy buffers with valid storage, ordinary
unmodified objects, sufficient memory, no concurrent mutation, hooks
observing temporary objects, custom method replacements or changes
to floating-point control during calls.

* The input is an exact C-contiguous two-dimensional ndarray or
  MaskedArray with 4,096 through 67,108,864 samples. Normalization
  supports unsigned bytes, signed and unsigned 16-bit integers and
  binary32 or binary64 in either byte order. The limits must already
  be set and be finite, bounded in magnitude by 10¹⁰⁰. The rounded
  difference must be in [10⁻¹⁰⁰, 10¹⁰⁰]. Linear stretch uses unit
  slope and zero intercept. Square root uses a finite replacement for
  invalid values. Explicit masks with hidden pixels use the original
  NumPy fill on eligible floating-point arrays. Hidden integer pixels
  use Astropy. Nonfinite samples after filling and binary64 magnitudes
  above 10¹⁵⁰ decline the fast path.
* Color lookup accepts ordinary listed or linearly segmented palettes
  of 1 through 65,536 colors, finite aligned native binary64 input up
  to the same bound, a boolean byte option and no alpha override.
  Matplotlib initializes its own lookup table, including the special
  colors. Byte conversion uses the original NumPy multiplication and
  cast for palettes in [0, 1]. Masked pixels take the bad color.
* Other signatures, missing or reversed limits, invalid calls, other
  stretches and incompatible arrays go through the reference methods.
  The original method handles autoscaling, including changes to limits
  and callbacks. The wrapper rechecks the active context, thread,
  backend and selected identities on each eligible call. Scope exit
  restores bindings it still owns, including during exception unwinding.
  Direct introspection of wrapped methods, arbitrary monkey-patching
  and resource exhaustion are outside the equivalence claim.

## What is proved

The [solver program](prove.py) checks satisfiable premises before
asking whether a counterexample exists. It proves five implications.

1. For binary32 and binary64 separately, a left shift discarding the
   sign and an unsigned bound on the shifted encoding exclude every
   infinity and NaN. The actual binary64 bound is stricter.
2. Interpreting the 16-bit FITS word as signed and adding 32,768
   equals flipping the high bit. These frames have unit scale and no
   BLANK marker, checked independently in their headers.
3. For a non-NaN binary64 input, either order of the two strict
   comparisons for clipping into [0, 1] gives the same bits, preserving
   signed zero at equality.
4. For the already rounded finite product of intensity and palette
   length N, the Rust selection and reference index adjustments agree.
   Negative values select N, values above N select N+1 and exactly N
   selects N−1. In range, truncation is floor. A true mask overrides
   all of these with N+2. Every selected index is in bounds.

The remaining argument is conditional. Decoding supported samples to
binary64 is exact. Both normalizers perform a subtraction followed by
a division by the same rounded span. The bounds prevent overflow.
Clipping precedes stretching. The [stock square root](https://github.com/astropy/astropy/blob/v7.2.4/astropy/visualization/stretch.py)
replaces results for strictly negative inputs at the original indices.
Directly choosing that replacement has the same effect for these
inputs under the stated error policy. The implementation uses the
same mask object for uncut masked data and the same NumPy masked array
constructor for the result. The palette step copies all four channels
from Matplotlib's own table. It reads a fresh table on every call.

This relies on matching IEEE rounding, gradual underflow, ordinary
NumPy casts, square root and clipping behavior. The solver checks
selected arithmetic identities. It does not verify the Rust compiler,
SIMD libraries, allocation behavior, unobserved state or all possible
Python objects.

## Checking the detector images

For [each of 24 exposures](independent.json) we verified the file
hash and decoded the primary HDU directly using the [earlier raw FITS
reader](../development296/independent.py). The [reconstruction](independent.py)
sorts all samples for the 0.5 and 99.5 percentiles. For each of the
65,536 possible unsigned input levels it computes the clipped intensity
with scalar Python arithmetic and `math.sqrt`, then looks up four bytes
using the pinned viridis RGB triples. Only the palette data is shared
with the color implementation.

All 206,069,760 decoded samples, intensity bits, masks, display limits
and RGBA pixels matched both local runs. Each configuration in each
hosted measurement also matched the independently reconstructed
color digest per image. The completeness claim covers these finite
images. The 24 palettes do not enumerate all floating-point limits,
rounding cases or arbitrary colormaps.

The [NumPy 2.4.6 record](numpy246.json) has the same display limits,
intensity hashes, palette and RGBA hashes for all 24 exposures. The
only differences in the records are two missing FITS dispatch events
per exposure. The [FITS path](../../../src/rastropy/_fits_image.py)
requires NumPy 2.5.5, so Astropy read the images on 2.4.6. Both
versions used Rust for percentiles, normalization and palette lookup.
Only the 2.5.5 runs have controlled timing results.

## Why the stock image changed

The [earlier guide](../development296/guide.json) and [new guide](guide.json)
agree on 26 of 28 observations, including both PNGs, the PDF, SVG,
photometry columns and transcript. The two synthetic input images
differ between hosts. All 28 observations agree across every
configuration **within** the new study. We retained exact comparisons.

The [stock-only experiment](compare_hosts.py) ran two fresh interpreters
on each machine. One used NumPy defaults, the other disabled X86_V4.
Neither imported Rastropy. The [hosted experiment](https://github.com/BowangLan/rastropy/actions/runs/50402109250)
retained both replicas. The table shows the reported NumPy target for
binary64 exp, sin and cos.

|Machine|Default|Reduced|Pixels changed out of 150,000|Maximum absolute change|
|---|---|---|---:|---:|
|[Local AMD](cpu-local.json)|X86_V3|X86_V3|0|0|
|[Hosted AMD](cpu-1.json)|X86_V3|X86_V3|0|0|
|[Hosted Intel](cpu-2.json)|X86_V4|X86_V3|275|7.10543 × 10⁻¹⁵|

The Intel pair reproduced both historical image digests by changing
only the NumPy CPU selection. This is evidence for a dispatch-dependent
difference in stock image generation. It does not isolate one ufunc
or establish portability to unmeasured hosts.

## Differential checks

The [size checks](boundaries.py) compare reference and scoped calls
on read-only planes of 4,095, 4,096, 4,097, 67,108,864 and 67,108,865
pixels. For both normalization and color lookup, [all ten cases](edges.json)
agreed on input bytes, output bytes, masks where applicable, result
types, layouts and writeability. Dispatch was absent one sample
outside either limit and present on both endpoints.

* [100 cases](../../../tests/test_image_rendering.py) compare numeric
  bytes and masks, ownership and aliasing, lazy limits, exceptions and
  warning sequences, palette edges and overrides, disabled and nested
  contexts, thread ownership, exception restoration and two Agg figures.
* The [upstream observer](upstream.py) runs the installed Astropy
  normalization and stretch modules and Matplotlib color tests with
  matching baseline images. The session without optional pandas had
  483 passes and two skips on each path. Adding pandas 2.3.3 produced
  [484 stock passes](stock.json) and [484 scoped passes](current.json)
  with one skip for the case requiring Matplotlib to be absent. All
  six PNG hashes and ordered outcomes matched. Ten byte color calls
  entered Rust. The upstream tests alone demonstrate no native
  normalization coverage. The dedicated tests and CCD checks provide it.
* The [record verifier](verify.py) compares 272 visits including
  warmups and separate memory audits. It checks release identities,
  outputs, schedules, dispatches, positive clocks and nested bounds,
  and requires rejection of 24 deliberate alterations per task.
  Process RSS comes from a fresh audit and includes imports. The
  [timing tests](../../../tests/test_display_charts.py) also reconstruct
  the paired intervals independently with Python medians and quantiles.
