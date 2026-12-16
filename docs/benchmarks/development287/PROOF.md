# Exact order statistics for repeated detector levels

[Kernel](../../../rust/src/spatial_median/palette.rs) · [Domain checks](../../../rust/src/spatial_median.rs)
· [CCDProc integration](../../../src/rastropy/_ccd_median.py) · [Z3 obligations](prove.py)

## Reference boundary

Retain the [existing input and scope contract](../../ccdproc-spatial.md#input-contract)
and [cosmic-ray semantics](../development267/PROOF.md). The accelerated
subproblem is a square, odd, origin-zero
[SciPy median filter](https://docs.scipy.org/doc/scipy/reference/generated/scipy.ndimage.median_filter.html)
with half-sample reflection on the two array axes. The caller is
[CCDProc 2.5.1](https://github.com/astropy/ccdproc/blob/2.5.1/ccdproc/core.py),
which uses Astropy CCDData. The
[cosmic-ray function](https://ccdproc.readthedocs.io/en/latest/api/ccdproc.cosmicray_median.html)
uses the result to flag high residuals and optionally replace them.
Column histogram reuse is related to [Perreault and Hébert (2007)](https://doi.org/10.1109/TIP.2007.902329).
The implementation here uses cumulative counts and exact repair of
ambiguous ranks. Runtime depends on the data and window size.

Only finite normal binary64 values and positive zero reach this algorithm.
Integer inputs through 32 bits and admitted float32 values promote exactly.
The array must contain 131,072 through 16,777,216 pixels, with at least
32 rows and 48 columns. The vector path requires x86-64 AVX2. A failed
compression attempt leaves the output untouched for the earlier Rust
rank filter. Unsupported CCDProc operations still take the reference
path. No histogram persists between calls.

## Why compressed codes preserve the answer

1. **Order.** Complement the bits of a negative double and flip only
   the sign bit otherwise. The resulting unsigned key preserves numeric
   order. Equal accepted values have identical representations, including
   zero. A shared right shift, saturating subtraction and clamping to
   65,535 preserve weak order. A sorted sample sets the shift and offset.
   Sampling errors can impair speed and cannot certify a bucket.
2. **Inverse.** Inspect every key and retain the first original bit pattern
   in each nonempty bucket. A different bit pattern makes that bucket
   permanently ambiguous. The sentinel is a NaN bit pattern excluded on
   input. Rare or ambiguous buckets collapse only with consecutive such
   buckets in sorted order. Every other occupied bucket receives a
   distinct code with its stored original value. Empty buckets represent
   no pixels. The lookup table is fully rewritten for occupied buckets
   on each pass. The cutoff starts at one and doubles. At 2²⁵ every
   bucket would be rare, so the loop must either fit the 2,048 codes or
   decline. It declines as soon as over one twelfth of the pixels lack
   an exact representative. This bound concerns source pixels. The
   number of windows requiring repair can differ.
3. **Window.** Each reflected halo position contributes once, including
   repeated occurrences of a physical edge pixel. For dimension `d`,
   take residue `u` modulo `2d` and use `min(u, 2d−1−u)`. Adjacent
   stripes recompute their own halo. Each stripe emits at most 64
   columns. A stripe of width `c` reads `c+n−1` columns for side `n`,
   including the final partial stripe. The insertions for rows 0 to `n−1`
   fill the first window. On each next row the algorithm removes the row
   inserted `n` steps earlier. Horizontal movement removes the left strip
   and adds the new right strip. Induction gives exactly `n²` samples
   for every output. Neither removal subtracts a missing count.
4. **Counts.** Write code `32g+j` with `0 ≤ g < 64` and `0 ≤ j < 32`.
   The two coarse vectors count levels up to each *group*, inclusively.
   Each group's fine vector counts levels up to each offset within
   that group. Vertical updates reach at most 16 before removal.
   The horizontal window holds at most 225 entries, including after
   the final addition. Byte additions and subtractions therefore have
   ordinary nonwrapping semantics. Flipping bit 7 converts an unsigned
   comparison to a signed one. A signed comparison on unmodified
   bytes would give wrong answers for some 13 × 13 and 15 × 15 windows.
5. **Selection.** Set `k = floor(n²/2)`. Take the first group whose
   cumulative count exceeds `k`. Both masks together have 64 bits.
   The last count equals `n²`, so at least one bit is set. Subtract
   the count before the selected group. The first fine count exceeding
   the residual rank gives the exact code of sorted element `k`.
   An unambiguous code has the same strict and inclusive rank cuts as
   its original value, even on ties. On an ambiguous code, copy the
   original reflected window and select the middle element by total
   order. No bucket center, reconstructed intensity or approximate value
   reaches the caller. The final conversion to input dtype is exact.

## Verification limits

The [solver checks](prove.py) prove 17 individual implications for
idealized keys, bucket merging, rank comparisons, byte bounds, masks and
index arithmetic. Each requires a satisfiable premise and an unsatisfiable
negation. The induction arguments above connect the local properties.
The solver does not translate machine code, prove the sample implementation
or validate library behavior. The argument assumes correct Rust slice
operations, integer intrinsics, CPU dispatch, total-order selection,
NumPy ownership and the pinned reference semantics.

[Rust tests](../../../rust/src/spatial_median/palette.rs) force code
2,047, collisions outside the sample, clamped tails, partial stripes and
rejection. [SciPy comparisons](../../../tests/test_spatial_palette.py)
and [CCDProc tests](../../../tests/test_ccdproc_median.py) exercise
dispatch, exact bytes, metadata, parent links, masks, edits to returned
objects, exits and failures. One test places adjacent doubles between
sampled positions until the ambiguous pixel count is one below, at or
one above the cutoff. Another forces two runs of rare values on opposite
sides of 31 common levels, then checks the number of exact selections
against SciPy. These finite tests provide empirical
evidence. The [detector checks](detectors.py) and [benchmark](run.py)
compare hashes under the usual SHA-256 collision-resistance assumption.
Scope counters describe the chosen path. They cannot establish parity.

Assume an ordinary main-thread call with unchanged dependency bindings and
no concurrent buffer edits. Arbitrary extensions, hidden library state,
warning locations, traceback text, allocator behavior, out-of-memory
failures and floating-point exception flags are outside these comparisons.
CCDProc's existing treatment of masks and uncertainties is unchanged.
An exact computation of the reference result makes no claim about its
suitability for identifying cosmic rays in any particular science image.
