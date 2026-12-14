# Clipping and combining CCD frames

[Contract](../../exposure-reductions.md) · [Measurements](REPORT.md) ·
[Reproduce](REPRODUCE.md) · [Scope and implementation](../../../src/rastropy/_ccd_stack.py)

## What the claim covers

This is a scoped accelerator for [CCDProc combine](https://docs.astropy.org/projects/ccdproc/en/latest/api/ccdproc.combine.html)
and Astropy's leading-axis clipped statistics. It uses the original
Astropy classes. Results depend on the pinned implementations of
[CCDProc 2.5.1](https://github.com/astropy/ccdproc/blob/2.5.1/ccdproc/combiner.py)
and [Astropy 7.2.4](https://github.com/astropy/astropy/blob/v7.2.4/astropy/stats/sigma_clipping.py).
The [numerical contract](../../exposure-reductions.md#common-numerical-limits)
and [earlier reducer argument](../development243/PROOF.md) give the
input and arithmetic limits. The extra stream path requires finite samples.

Assume ordinary, valid NumPy buffers, live owning objects, a standard
CPython 3.12 runtime on Linux x86-64, NumPy 2.5.5, adequate memory, masked
floating exceptions, nearest-even rounding and gradual underflow. No
concurrent writers, custom native hooks, mutation of library code or
side-effecting log listeners. Hardware status flags, allocation schedules,
Python tracebacks, timing and logging source line numbers are outside
the comparison. The scope checks selected identities, defaults, compiled
functions against installed sources, and the CCDProc source digest. It
cannot defend against arbitrary interpreter modifications. Imports inside
the scope may retain aliases to wrappers, which delegate after exit.

## Structural arguments

1. A frame contains `P` independent detector positions. For a tile
   starting at `t`, width `w = min(512, P − t)`, frame `j` and offset `i`
   with `0 ≤ i < w`, source element `t + i` goes to `j w + i`. Consecutive
   tiles cover each position once. With at most 64 frames the extent is
   at most 32,768 elements. Each tile reuses a float64 buffer and two
   one-byte mask arrays, 320 KiB at maximum size, plus reduction
   scratch, references and final outputs. This excludes contiguous
   crop copies and Astropy's first-frame copy. The GIL stays held.
   The [Rust stream](../../../rust/src/fused_stack.rs) takes read leases
   and writes to fresh output arrays. Boolean storage is read as bytes.
   Unsupported samples and insufficient counts discard every temporary
   result, including positions computed before a failing last tile.
2. Integer samples up to 32 bits and normal float32 samples convert
   exactly to binary64, as in the CCDProc default stack. A pixel's
   clipping bound uses all values before applying the input CCD mask.
   Astropy's [bound computation](https://github.com/astropy/astropy/blob/v7.2.4/astropy/stats/src/compute_bounds.c)
   uses the population variance about the mean even for a median center.
   Computing a median rearranges the buffer used by the following
   summation. We reproduce [Wirth selection](https://github.com/astropy/astropy/blob/v7.2.4/astropy/stats/src/wirth_select.c)
   and evaluate the upper rank first on even lengths. A different
   evaluation order in another C build needs separate validation.
3. Bounds are inclusive. Each changing pass compacts the current
   survivors in the post-selection order. Each such pass strictly
   decreases the count. An unbounded request can stop after at most
   the starting count plus one passes. Compare the **original** samples
   with the **final** bounds, which can widen. A zero retained count
   declines. Apply the preexisting CCD mask by bytewise OR afterwards.
4. For a fixed position, each live value increases the count once.
   A successful reduction has `N > ddof`, so no division by zero and
   no fully masked output positions. Final sums use frame order.
   Standard deviation takes a second pass using the rounded mean.
   The median of absolute deviations uses the same set of live values
   as the median. Their order can change since only ranks are required.
   The result is multiplied by 1.482602218505602 and then divided by
   `sqrt(N)`. Average and sum uncertainties preserve the [original
   operation order](../../../rust/src/exposure.rs).
5. Direct Combiner methods create a new CCD image and set `NCOMBINE`.
   The outer function instead copies the first input, including its
   header, and supplies the new data, mask and parent-linked uncertainty.
   A clipped statistics call returns a mean, a median view and a standard
   deviation. Scope entry and exit change class and module bindings on
   the main thread. A replaced binding remains untouched at exit. A
   previously captured bound function or a fresh context cannot invoke
   whole-list acceleration outside its owner.

## Machine-checked statements

The [solver program](proof.py) checked that each hypothesis was
satisfiable before asking Z3 for a counterexample. All 27 negated
lemmas were [unsatisfiable](raw/proof.json). They concern bounded
index arithmetic, tile coverage and uniqueness, counts, divisors,
median indices, byte-mask union, bit tests, selected real identities
and zero sign. The selector lemmas cover index conventions. They do
not prove the complete selection loop, Python-to-Rust translation,
compiler evaluation order, or equivalence of floating-point programs.

## Empirical checks

* The [reduction sweep](sweep.py) enumerates 960,792 ordered words of
  lengths 2 through 7 over seven tokens, including signed zeros, one
  adjacent representable pair, a missing sample and an excluded finite
  value. It checks empty lanes by batch decline, and uses a separate
  129,969 seeded positions across lengths 2–64. For the stream, it
  substitutes a masked finite value for each NaN in the reduction-only
  comparison. [Both result hashes match](raw/sweep.json).
* The [clipping sweep](clip_grid.py) enumerates all 97,650 words of
  lengths 2 through 7 over five finite values. For each of seven
  settings it takes the reference mask, then probes every frame of
  each nonempty lane by excluding other samples **after** clipping.
  For an expected live frame the tested sum must equal that frame.
  For an expected rejection retain one known survivor as well. An
  unintended second sample differs from that survivor, changing the
  sum or producing nonzero scatter on this alphabet. This checks
  [4,936,568 decisions](raw/clip_grid.json) including layout padding.
  A batch containing an empty lane must decline. Only one-pass mean
  with MAD is included in this grid because a zero MAD can reject all
  samples before the next pass. The [separate tests](../../../tests/test_fused_stack.py)
  include symmetric nonempty examples with further passes and warning
  comparisons on empty outputs.
* [CCDProc tests](../../../tests/test_ccdproc_fused.py) compare input
  state, output array bytes and ownership, masks, units, uncertainty
  links, headers, WCS fallback, logs, exceptions, warnings promoted to
  errors, active and inactive scopes, replacements and cross-thread use.
  The observed [calibration](raw/calibration.json) checks 27 stages and
  two serialized products from fourteen images, including an additional
  run with the FITS decoder enabled.
* The [FITS oracle](oracle.py) reads header cards and big-endian signed
  samples directly. With unsigned detector values `x`, sum `S` and sum of
  squares `Q`, compare `(6x − S)²` against `4(6Q − S²)` in int64. The
  [record](raw/oracle.json) distinguishes exact ties and decisions
  made by rounded bounds. The independent median and MAD use sorted
  lists with an upper sentinel. The count is checked to be five or six
  on every observed pixel. No tolerance is applied to the final arrays.

## Limits

Tests do not exhaust possible floating values, strides, masks, headers,
callbacks, error sequences or downstream recipes. CCDProc's NumPy
callback reducers can use different summation orders on other layouts.
The full test run gives empirical evidence for this build. The
[historical x87 discrepancy](../development242/PROOF.md#time-series-state)
in a different time-series test remains unresolved. Shared callables
and recovered data hashes do not constitute a proof of universal
behavioral parity. The comparisons assume a trusted host and collector.

