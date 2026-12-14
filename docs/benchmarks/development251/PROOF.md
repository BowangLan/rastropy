# Behavioral contract for FITS decoding and CCD preparation

There are two separate questions. Does `accelerate_fits()` preserve the
original functions and HDU state? Does the new `prepare_ccd_image`
convenience function implement the stated composition of ordinary
Astropy and NumPy operations? The second operation has no identically
named Astropy counterpart. It cannot count as another accelerated
Astropy API.

## Reference and assumptions

The observations use unmodified Astropy 7.2.4, NumPy 2.5.5 and CPython
3.12.16 on little-endian Linux x86-64. See [Astropy's FITS image model](https://docs.astropy.org/en/stable/io/fits/usage/image.html),
[the original scaling code](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/hdu/image.py)
and [the file reader](https://github.com/astropy/astropy/blob/v7.2.4/astropy/io/fits/file.py).
The supported inputs have valid metadata, aligned storage where
required by the native functions and enough memory for the result.
File contents, file position, Python bindings and input arrays must
remain stable except for the reader's own activity. In particular
no external process may truncate a mapped file. The assumptions exclude
hostile custom buffers, concurrent writers, changes to the floating-point
environment and asynchronous exceptions during the operation.

## Private read invariant

1. The [scope](../../../src/rastropy/_fits_image.py) keeps all public
   names and actual Astropy classes. Only the owning main-thread
   context can select this path. The state checks cover the original
   reader and scaling hooks. A binding that has been replaced during
   scope teardown is left alone. Other threads can observe a temporary
   wrapper but do not enter the native code through it.
2. The new optimization accepts an exact primary or image HDU with
   default unsigned handling, unit scale, the appropriate pseudo-integer
   offset and no blank value. Its local read-only buffered file must
   be uncompressed and non-mapped. Arrays need one to six positive
   axes and 4,096 through 2³⁰ storage bytes. Other calls retain the
   existing two-buffer or upstream path. The guard never permits
   in-place decoding in the caller's memory buffer or a mapping.
3. Astropy's raw data reader still seeks, reads, reshapes and restores
   the original file position, including its exception paths. On the
   admitted path binary `fromfile` reads the same count and width.
   Requesting the destination integer dtype changes the interpretation
   of the bytes without changing their storage. The reshape view must
   have a contiguous owning parent with the same dtype and length.
   CPython reference counts check for unexpected aliases. If ownership
   is unexpected, reinterpret the bytes as the original storage dtype
   and call the existing scaling code without repeating the read.
4. Release the view and reshape the owner without changing its size.
   For each word the [decoder](../../../rust/src/fits_image.rs)
   toggles the first stored high bit and reverses its bytes. Interpreted
   in little-endian order this toggles just the numerical sign bit.
   Adding 2^(bits−1) to a signed value in the original range yields
   precisely this unsigned code. For 8-bit storage the signed result
   is the original unsigned byte minus 128. Both endpoints fit.
   Every word is independent. Rust writes through a checked mutable
   byte slice, with no unaligned typed access.
5. The result is a new owned, writable array. Astropy handles lazy
   access, caching, subsequent header adjustments, extension fallback,
   resource closing and verification. This argument assumes ordinary
   CPython and NumPy ownership, unmodified method implementations and
   no hidden references to the private reader buffer. It does not
   guarantee identical trace events, object addresses, incidental
   reference counts, exception tracebacks or byte-for-byte process state.

## Flat and image algorithm

[The reference expression](../../../tests/test_ccd_prepare.py) loads
physical uint16 values, subtracts a separate binary32 row mean from
each frame, normalizes the flat by its median over all data columns
and all rows, masks the science image, copies a window and optionally
uses Astropy interpolation. The reference and the [Python helper](../../../src/rastropy/nddata/_prepare.py)
apply inclusive cuts rounded to float32. The operation returns a plain
array. It does not preserve FITS headers, calibrate flux or infer a WCS.

For an overscan width w in {1, 2, 4, 8, 16, 32, 64}, let S be the
sum of the w detector readings on the current row. A corrected pixel
p has value `(p w − S) / w`. Define B = 65535 w. Then the following
facts justify [the native code](../../../rust/src/flat_mask.rs).

* All partial sums lie in [0, B]. The signed numerator is in [−B, B].
  They fit in the 24 significant bits of binary32. Division by w is
  exact. Each individual row mean and subtraction is exact, assuming
  round-to-nearest and ordinary IEEE arithmetic. The sign of a zero
  result from subtracting equal nonnegative values is positive.
* Translating the numerator by B gives a histogram index in [0, 2B].
  Translation and multiplication by a positive w preserve order and
  equality across rows. One count is added per data pixel. At most
  2²⁷ input samples are admitted, so no 32-bit bin or prefix can wrap.
  The largest histogram has 8,388,481 bins and uses just under 32 MiB.
* For n data values take ranks `(n−1)//2` and `n//2`. The first bin
  whose inclusive prefix exceeds a rank contains that order statistic.
  This follows by induction on the prefix, including empty bins and
  tied values. Calling the two bin indices a and b, the median is
  `(a + b − 2 B) / (2 w)`. This includes odd n because the indices
  coincide. The absolute numerator is at most 8,388,480. NumPy's
  selected average and the translated integer expression have exact
  operands and results at every step.
* A nonzero median has magnitude at least 1/128. A nonzero response
  has magnitude at least (1/64)/65535 and at most 65535 × 128. These
  values fit in the normal binary32 range. The final division may
  round. The implementation uses binary32 division in the original
  order, then compares the rounded value to both inclusive cuts.
  Multiplying by a precomputed reciprocal could change a boundary.
  Rust assumes the compiler and NumPy produce the same rounded division.
* The flat always uses the full trimmed detector field. Only output
  positions in the requested window are evaluated for masking. Skipping
  other positions does not change their neighbors or the normalization.
  The row-stride checks require matching shapes, valid non-overlapping
  input sections and a disjoint aligned writable output. The histogram
  is complete before any output write. A zero median declines without
  writing. NumPy then performs the divide using its original warning
  and floating-point error policy.
* The helper can donate its fresh array to the existing sparse repair
  routine. The complete patch is computed before the first write,
  so no repaired sample becomes an input to another estimate.
  The public interpolation helper still copies. See the [previous
  argument and exclusions](../development250/PROOF.md). On decline
  the original Astropy function receives the prepared array.

## Proven formulas and empirical evidence

[Z3 4.15.4](proof.py) checked satisfiable preconditions before each
negated claim. All [71 negations](raw/proof.json) were unsatisfiable.

| Checks | Coverage |
|---:|---|
| 12 | Decoding arithmetic, inversion and byte permutation for four word sizes |
| 42 | Row sums, histogram bounds, ordering, ties, numerator limits and the central average for seven widths |
| 5 | First crossing induction step, counter bounds, rank and odd/even identities |
| 9 | Signed 24-bit conversion and exact binary scaling verified by round trips |
| 3 | Row offsets, byte-size bounds and comparisons of equal binary32 ratios |

These results prove the stated formulas in the model. They do not
connect compiled instructions or every Python control path to the
model. In particular the ratio comparison assumes equal rounded ratios.

[All-code ramps](detector.py) use four pedestals per overscan width.
An independent oracle sorts signed integers, forms each ratio in
Python and packs to binary32. All 1,835,008 [samples](raw/detector.json)
matched including all 65,536 detector codes per case. The oracle
assumes its wider intermediate produces the same rounded binary32
values on these cases. The [differential tests](../../../tests/test_ccd_prepare.py)
also compare against NumPy directly, including 128 generated examples.
They check endpoints, next representable thresholds, negative or zero
medians, unequal shapes, warnings, invalid kernels and return-buffer
independence. The [FITS tests](../../../tests/test_fits_owned.py)
compare storage, output flags, header text, lazy state, section reads,
file offsets, close, mutation, truncated files and exceptions.
The [audit tests](test_verify.py) reject reordered or corrupted records.

These are empirical checks. Untested data, future releases, modified
readers, host behavior, out-of-memory failures, foreign pointer
aliasing and concurrent mutation remain unproved. Digest comparisons
assume SHA-256 collision resistance. Checksums cannot attest to the
machine that performed the run. The measurements do not determine
how often astronomers execute a given operation.
