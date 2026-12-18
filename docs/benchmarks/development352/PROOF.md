# What the return check guarantees

## Observable contract

[Reproject 0.21.0](https://github.com/astropy/reproject/blob/v0.21.0/reproject/_wcs_utils.py#L38-L52)
takes the forward pixel coordinates and projects them back. A discrepancy
**strictly greater than one pixel on either axis** makes the location
invalid. If any position fails, the reference copies the output axes and
replaces both components there with NaNs. Equality at one pixel passes.

The [opt-in path](../../../src/rastropy/wcs/_grid.py) changes the return
decision only. It saves the forward values from the existing tiled
WCSLIB and frame transformation before the reverse call can touch
them. A tile contains up to 32,768 positions. If any position fails
the geometric guard, the **entire tile** uses the existing reverse
transformation. If that route detects a rejected pixel, or if the
17-point reference call disagrees, discard the tentative grid and
delegate the call to the original implementation. The guard never
supplies a replacement coordinate. User arrays are separate from
scratch buffers.

Each retained mapping is keyed by the two WCS models, the coordinate
inputs and the checked mode. The scope has a fixed configuration.
[Retention](../development311/PROOF.md) and [sampling](../development291/PROOF.md)
have their own obligations. A hit can reuse a projection, while the
sampler must still read the current image. Scope exit releases entries
and restores owned bindings. The caller can inspect `bounded_pixels`
for successful newly projected positions. Timings, private allocations,
profiling events and these additional counters are outside the stock
numerical contract.

## Admitted geometry

Use the [tiled mapping assumptions](../development286/PROOF.md), the
[WCS model checks](../../../src/rastropy/wcs/_reuse.py) and the live
binding, layout and floating-point checks. The measured platform is
little-endian Linux x86-64 with Astropy 7.2.4, WCSLIB 8.4, PyERFA
2.0.1.5 and ordinary binary64 arithmetic. Both WCS objects must have
simple undistorted celestial axes in degrees with matching ICRS or
matching FK5 J2000 frames. Dense input coordinates have 65,536 to
16,777,216 positions. No concurrent mutation of inputs, WCS objects,
frame registries, callables or rounding modes is allowed. Assume normal
execution without asynchronous exceptions, resource exhaustion or
external observation of private library caches.

The additional [Rust checks](../../../rust/src/wcs_roundtrip.rs)
restrict both planes. Each has a standard TAN or orthographic SIN
projection with the usual pole, zero offset and scale. Reference right
ascension is in [8°, 352°] and absolute reference declination is at most
55°. Pixel magnitudes and reference pixels are at most 2²⁰. Matrix
entries are at most 0.05° per pixel in absolute value. After conversion
to radians the absolute determinant must be at least 10⁻¹³ and the
inverse infinity norm at most 500,000 pixels per radian. Each row's
sum of absolute contributions is at most 0.125 rad. The squared plane
radius is at most 1/256. The reverse frame matrix must agree with the
identity to 10⁻¹² per entry. The actual FK5 rotation is used.

## Conditional argument

1. For concrete zero-origin pixel vector `p`, write its plane offset as
   `M (p + 1 − CRPIX)`. Write `(u, v)` for the source offset and
   `(h, k)` for the offset of the actual forward result on the detector.
   In the east, north and radial basis at the detector center, TAN
   represents the ray `(h, k, 1)`. SIN represents the near-side unit
   ray `(h, k, sqrt(1 − h² − k²))`. These are the real-valued projection
   identities for the restricted convention. See WCSLIB's
   [projection formulas](https://github.com/astropy/astropy/blob/v7.2.4/cextern/wcslib/C/prj.c)
   and [spherical rotations](https://github.com/astropy/astropy/blob/v7.2.4/cextern/wcslib/C/sph.c).
2. Rotate that ray into the source basis. Require its radial component
   to be at least 0.99. The denominator `s` for TAN is this component
   and for SIN it is the ray length. Both are positive. For each
   transverse component `a` and expected offset `b`, the test
   `abs(a − b s) ≤ 10⁻⁹ s` implies `abs(a/s − b) ≤ 10⁻⁹` in real arithmetic.
3. **Unproved numerical assumptions** are essential here. Assume the
   reference return is finite and warning-free and its plane residual
   differs from this model by at most 10⁻⁷ rad on each axis, including
   the rounded guard, trigonometry, WCSLIB, ERFA and frame transformations.
   Assume its effective inverse row sums are at most 510,000 pixels
   per radian and all remaining linear, origin and subtraction rounding
   contributes at most 1/64 pixel per axis.
4. Each returned component then differs from its starting pixel by at
   most `510000 (10⁻⁷ + 10⁻⁹) + 1/64 = 0.067135` pixel. This is strictly
   below one. For every accepted position the original rejection bit
   stays false. For an entirely accepted grid the reference returns
   its unmodified forward result.

[Five solver checks](prove.py) establish the radius, denominator,
residual, pixel budget and selection implications in the stated real
and integer models. Each assumption set is checked for satisfiability.
They do **not** establish the floating-point budgets, the projection
identities in the compiled libraries, the absence of side effects, or
the pre-existing tiled forward equivalence. The 17 samples can catch
some disagreements and cannot certify every position. These gaps are
why the new option defaults to off.

## Empirical checks

* The [independent audit](audit.py) explicitly evaluates both stock
  directions for every location on the 2,201 × 1,800 rectangle of
  each of eight detectors, including off-detector areas. Across
  **31,694,400 pairs**, all forward coordinate bytes, shapes, strides,
  dtypes, flags and within-result sharing matched. Input bytes were
  unchanged, no warnings were recorded, and the largest observed
  reverse discrepancy was below 4.14 × 10⁻¹⁰ pixel. The
  [digests](full-grid.json) agree with the earlier full-grid records.
  The timed coadds use smaller detector footprints.
* The [boundary comparison](boundary.py) fills the cache from a
  nearest-neighbor call, overwrites both returned arrays, then checks
  bilinear sampling against stock transforms and interpolation on
  64-row strips with global indices. Every pixel and footprint byte
  matched at 512² and 4,096². The [largest plane](boundary.json) has
  16,777,216 positions of which 514,070 are covered. This enlarges
  the output field around one observed image. It uses a separate
  1 GiB retention budget.
* The [focused tests](../../../tests/test_wcs_roundtrip.py) cover
  TAN and SIN in both directions, both frames, cache and input changes,
  partial tiles, mismatched shapes, warning and exception comparisons,
  disabled paths, model limits and damaged interior values. Broader
  [mapping](../../../tests/test_pixel_mappings.py) and
  [sampling](../../../tests/test_wcs_sample.py) suites check failures
  and state restoration. [The launcher](../../../tests/test_script.py)
  also checks disabled acceleration and changed source intensities.
* The [timing study](REPORT.md) includes 108 fresh interpreters across
  three sizes. Every visit matched its archived scientific record.
  The verifier checks the balanced schedule and rejects 31 damaged
  examples per size. [Independent tests](../../../tests/test_roundtrip_charts.py)
  count all 6,435 sorted eight-draw samples with permutation weights.
  Counting every ordered resample changes two displayed upper bounds
  versus the prespecified Monte Carlo estimate for four images. The
  resulting classifications agree throughout.
* The [hosted installed-suite comparison](https://github.com/BowangLan/rastropy/actions/runs/50393131397)
  used [this observer](upstream.py) at
  [541ca9c](https://github.com/BowangLan/rastropy/tree/541ca9c8be13f51b9aa77d6243d40e96536ad42d)
  with unchanged numerical sources. In both processes 532 tests passed,
  141 skipped and 138 were deselected. The [stock](suite.json) and
  [scoped](upstream.json) records agree on file hashes, package versions,
  ordered outcomes and all 25 warning records. This exercised 408 Rust
  image samples and 3,514 fallbacks with **zero** new projections or
  bounded positions. It checks compatibility of the wider scope.
  Coverage of the new geometry comes from the targeted checks above.
  A separate local run produced the same stock digest but its scoped
  process was interrupted by SIGTERM. It contributes no paired result.
