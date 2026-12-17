# What the percentile path preserves

## Reference and domain

[Astropy 7.2.4](https://github.com/astropy/astropy/blob/v7.2.4/astropy/visualization/interval.py)
filters nonfinite and masked values, optionally samples with replacement
and calls NumPy percentile with a pair of probabilities. The
[wrapper](../../../src/rastropy/_image_limits.py) replaces the inherited
`get_limits` method only in an explicit scope. The comparison includes
the returned tuple, each scalar's type and bits, the input bytes,
subsequent use of the interval, random draws, warnings and exceptions.

Assume standard CPython, unmodified libraries and class dictionaries,
valid arrays whose backing storage remains readable and unchanged during
the call, and no concurrent writers. Tests use Linux x86-64, CPython 3.12,
Astropy 7.2.4, NumPy 2.4.6 or 2.5.5, nearest-even arithmetic, gradual
underflow, masked hardware exceptions and default NumPy error handling.
The scope checks Astropy's source digest, function origins, selected
bindings and numerical versions. Those checks cannot prove that all
dependencies, dispatch settings and globals are original.

The fast domain contains exact `PercentileInterval` and
`AsymmetricPercentileInterval` objects with no sampling, and ordinary
non-scalar, C-contiguous ndarrays containing 2¹⁶ through 2²⁸ values.
Input representations are unsigned bytes, little- or big-endian signed
or unsigned 16-bit integers and binary32 or binary64 floats. Percentiles
are Python integers or floats or NumPy float64 values in [0, 100].
The two levels may coincide or appear in reverse order.

The implementation delegates masked or sampled calls, negative floating
zero, all-invalid inputs, quantities, subclasses, foreign layouts,
other dtypes, out-of-range levels and unknown library profiles.
A negative zero may compare equal to a positive zero while carrying
a different bit. In that case NumPy partitioning determines which sign
survives. No shortcut is taken. Astropy handles its original random
draws, failure paths and warnings. The original interval call still owns
`clip`, `out` and aliasing, and the original stretch and normalization
objects are retained.

## Algorithm and proof obligations

[The Rust kernel](../../../rust/src/image_limits.rs) borrows a read-only
byte view while holding the GIL. It decodes complete words in the declared
byte order without typed pointer casts. It does not modify the input
or retain a reference. Its largest count table occupies 256 KiB.

1. Unsigned integers index a histogram directly. XOR of the top bit
   maps a signed 16-bit value to its rank among 16-bit representations.
   Floating keys invert negative words and flip the sign bit of
   nonnegative words. The resulting unsigned order agrees with finite
   numerical order after excluding negative zero. Invalid floats and
   negative zero are tagged with two high words outside this range.
2. Write N for the finite count. For each percentile the fractional
   position is `(N−1) × q` with q obtained using NumPy division by
   100. A target rank r is the floor of this position or its next
   neighbor, capped at N−1. Counts and ranks fit in u32. The histogram
   scan skips a bin exactly when its count is at most the residual rank.
   Subtracting that count maintains the residual rank in the remaining
   suffix. The last occupied bin cannot be skipped by a valid rank.
3. A histogram of high words partitions the sorted sequence into
   consecutive blocks. Refining only the selected prefixes preserves
   the residual rank by the same argument. Each step appends 16 more
   bits. Binary32 needs two words and binary64 needs four.
4. For binary64, when the selected high words contain at most 262,144
   values in total, collect those values in a vector with at most
   2 MiB of key storage. Each selected prefix contributes once even
   if several ranks request it. Removing earlier unselected prefixes
   subtracts exactly their population from the global rank. Rust
   `select_nth_unstable` may reorder this private vector between queries
   while preserving its multiset. Otherwise the bounded histogram
   refinement handles concentrated or constant images.
5. Decode the four neighbors, restore the original arithmetic dtype
   and use the installed NumPy linear interpolation helper. This keeps
   the original subtraction width (including signed integer wrap),
   the interpolation branch at weight 0.5 and NumPy's last-index
   convention. Moving subtraction to binary64 can change observable
   results even when all pixel values are exactly representable there.

[The solver](prove.py) checks ordering and inversion, sentinel separation,
prefix bit extension, histogram rank progress, the compact-rank identity
and scratch bounds. For four sorted prefixes with equal populations
on equal keys it also checks that visiting the first occurrence of each
prefix counts every block once and assigns its correct compact offset.
The argument connecting these lemmas by induction, the implementation's
correspondence to the model, the histogram contents, the standard-library
selection contract, rank
arithmetic and NumPy interpolation remain assumptions or manual reasoning.
There is no mechanized proof for the Rust or Python program as a whole.

## Evidence and limits

* The [size check](boundary.py) calls the actual methods on read-only
  byte arrays at both public cutoffs and one pixel on either side.
  Five scattered nonzero pixels give known adjacent ranks at the end
  of the zero background and near the maximum. The [record](boundary.txt)
  gives the pixel count, selected backend and the little-endian bytes
  of both binary64 limits. Above 2²⁸ the private kernel must decline
  and the public path must delegate. Below 2¹⁶ only the public path
  delegates. These six sizes exercise byte images. Full-size arrays of
  every representation, including 2 GiB binary64 images, remain untested.
* The unsigned byte kernel is checked exhaustively for lengths 1 through
  6 over the alphabet {0, 1, 255} with four probability pairs, (0, 1),
  (0.5, 0.5), (0.75, 0.25) and (0.99, 0.01). All 4,368 cases check the
  count and all four neighbors against a full sort. This bound applies
  to the private kernel. The public scope delegates such short images.
  Separate full-size float images with 1 through 16 and other sparse
  finite counts test the public path near integer ranks.
* [Differential tests](../../../tests/test_image_limits.py) compare
  dtypes, byte orders, ties, extremes, nearby percentiles, subnormal and
  nonfinite values, sparse and dense buckets, data changes between calls,
  negative zero, empty images and unsuccessful calls. Tests cross the
  compact selection threshold in both byte orders. They cover random
  sampling, odd byte offsets, threads, original bound methods, nested
  scopes, environment overrides, output buffers and restoration on
  exceptions. Invalid output shapes, integer arrays and read-only
  destinations must reproduce the original error type and message,
  keep their bytes and allow the next call to fill a valid destination.
  With Matplotlib installed the tests compare callback order, limits
  after reset and reuse, and the masks and bytes produced by the
  square-root stretch.
* [Astropy's original test modules](upstream.py) run separately on
  stock and scoped methods. Many use tiny arrays that intentionally
  delegate. Their success cannot establish native coverage.
* The [independent detector check](independent.py) reads the 24 original
  signed big-endian image buffers after decoding the primary FITS header.
  It applies the integer offset, sorts entire images, and reconstructs
  percentile interpolation, the square-root stretch and thumbnail pixels.
  For row correction it sorts the last 32 pixels separately, averages
  the middle pair and subtracts in doubled integer units. These differences
  are exact multiples of 0.5 within the binary32 range of exact half-integers.
  The [records](independent.json) provide a separate check of both limits
  and decoded contact sheets. This reader is specific to these files.
* Astropy's complete bitmap and Photutils outputs are checked against
  the original workflows. The controlled clock, file metadata and
  plotting environment constrain the result. Cross-platform plot identity,
  every mutable attribute, exact tracebacks and warning locations,
  profiling hooks, hardware status flags, allocation failures, concurrent
  mutation and arbitrary patched libraries remain outside the claim.
