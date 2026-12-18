# What is equivalent in the M17 display path?

[Python checks](../../../src/rastropy/_image_rendering.py) ·
[Rust implementation](../../../rust/src/display.rs) ·
[Reference Colorizer](https://github.com/matplotlib/matplotlib/blob/v3.11.2/lib/matplotlib/colorizer.py#L108-L147) ·
[Reference normalization](https://github.com/matplotlib/matplotlib/blob/v3.11.2/lib/matplotlib/colors.py#L2496-L2570) ·
[Reference palette](https://github.com/matplotlib/matplotlib/blob/v3.11.2/lib/matplotlib/colors.py#L792-L852)

## Contract

Use `accelerate_image_rendering(fused=True)` on the main thread with
exclusive access to the image, limits, palette and Python bindings.
The [existing rendering checks](../development354/PROOF.md) still apply.
Use Astropy 7.2.4, Matplotlib 3.11.2, NumPy 2.4.6 or 2.5.5, the
standard floating-point environment and the checked module sources.
The new entry point requires the following conditions.

* Call the original Matplotlib Colorizer with one positional image.
  Keep normalization enabled, omit alpha or use None and choose a
  boolean bytes flag. Use a standard Normalize with clipping off,
  finite preset binary64 limits of magnitude at most 10¹⁰⁰ and a
  rounded positive difference between 10⁻¹⁰⁰ and 10¹⁰⁰ inclusive.
* Use a plain ndarray or MaskedArray with the nomask sentinel.
  The image has two dimensions, aligned native binary64 storage in
  C order, 4,096 to 67,108,864 samples, no dtype metadata and no
  magnitude above 10¹⁵⁰. The native scan rejects NaNs and infinities
  by their encodings before performing arithmetic.
* Use a prepared standard listed or linearly segmented colormap,
  with one through 65,536 entries. The initialized lookup table has
  four binary64 components per row and three extra rows. Byte mode
  requires palette components in [0, 1]. NumPy still converts that
  table to bytes before Rust reads it.

On a miss Matplotlib runs its original Colorizer pipeline. Eligible
component calls can still use the pre-existing scope. This includes
the first conversion of a new palette. Matplotlib initializes it.
Autoscaling, limits and callbacks remain with Matplotlib. A changed
palette or limit is read again on the next call. On exit the context
restores each method it still owns, including during exception unwinding.

## Argument and checked obligations

Normalize copies the input and performs in-place subtraction followed by
division. Its only externally visible result here feeds the colormap.
Fixed limits avoid autoscaling. A ready palette avoids initialization.
With no mask and no nonfinite values, elementwise computation commutes
with visiting the next pixel. The new loop subtracts the lower limit,
divides by the same rounded difference, then multiplies by the palette
size. The intermediate normalized plane is unnecessary. The division
is essential. Multiplying by a precomputed reciprocal can move a
sample across a color boundary.

The [solver checks](prove.py) prove four implications. They check
nonempty premises, two conservative bounds on intermediate magnitudes,
the palette row for every finite rounded product and the byte offsets
of rows and pixels. The bounds allow a factor of two around decimal
input limits and assume each rounded magnitude is at most twice its
exact magnitude plus one. This suffices to exclude overflow here.
The table proof handles underflow to signed zero, negative inputs,
the exact top endpoint and out-of-range colors through the common
rounded product. For nonnegative products below the table length
integer truncation equals floor. At the top endpoint the last regular
color wins. Outside the interval the special colors win. Each copy
writes four components to a fresh C-order result.

The proof assumes the same binary64 rounding of each primitive
operation in both builds, gradual underflow and no reassociation.
It does not prove compiler behavior, NumPy dispatch, Python descriptors,
Matplotlib itself or all possible warning states. The maximum output
size is 2³¹ bytes on the supported 64-bit hosts. Resource exhaustion,
arbitrary patched dependencies, concurrent mutation and inspection of
the temporary method bindings are outside this argument.

## Empirical checks and remaining limits

The [differential tests](../../../tests/test_image_rendering.py) compare
bytes, ownership, layout, writeability, input aliasing, recorded warnings
and exception types and messages. They include every bin edge and both
adjacent binary64 values across six palette lengths, two palette classes,
both output formats and four ranges. Further cases exercise callbacks,
lazy initialization, replacement of limits and palettes, nested scopes,
worker threads, nonnative arrays, invalid keywords, signaling NaNs,
nonstandard error settings, clipping and restoration on exceptions.
The reciprocal regression uses a span of 49.

The [worker](worker.py) checks the complete scientific record against
the [frozen Astropy observation](../development290/README.md), including
output arrays and the encoded PNG, SVG and PDF files. The independent
color clock also compares all RGBA bytes with the first stock visit.
This validates sampled workloads. The [geometric assumptions for
the return check](../development352/PROOF.md) remain open. The chart
cannot establish equivalence on every sky field, image or library build.
