# WCS compatibility and numerical obligations

For repeated reprojections with the original Astropy class see
[reuse of SIN and TAN grids](wcs-reuse.md). That scope retains original
WCSLIB results. The subclass discussed below also has an independent
numerical TAN implementation.

`rastropy.wcs.WCS` subclasses Astropy's WCS. The original WCSLIB
parameter object, metadata, FITS generation, distortion iteration and public
argument conversion remain Astropy's implementations. Other public exports,
including the `_wcs` extension and exception classes, are reference objects.
Exact WCS class identity and pickle bytes therefore differ. Importing this
subclass leaves Astropy untouched. [Deep copying](frame-copies.md) has a
separate optimization and an optional scope for original Astropy imports.

## Sky axes and pixel sizes

For an existing Astropy WCS, use `with rastropy.accelerate_wcs_axes():`
around a loop that selects `w.celestial` or calls
`astropy.wcs.utils.proj_plane_pixel_scales(w)`. WCSLIB still selects
axes and supplies normalized coefficients. Rust handles eligible axis
metadata, cache copies and small column norms. Pixel area still uses
NumPy's determinant after selecting the sky projection.

The [BASS example](scripts.md#measuring-projected-pixel-sizes) runs
unchanged inside the CLI scope. The [charts](benchmarks/development360/README.md)
separate metadata work from a complete FITS job. The [parity contract](benchmarks/development360/PROOF.md)
documents which inputs take each path and what remains unproven.

## Reading image headers

The local constructor prepares supported two-axis TAN, SIN and TAN-SIP
headers in Rust. For existing code, keep the original class and use a scope.

```python
from astropy.io import fits
from astropy.wcs import WCS
from rastropy import accelerate_wcs_headers, capture_dispatch

with fits.open("image.fits") as hdus:
    with capture_dispatch() as calls, accelerate_wcs_headers():
        w = WCS(hdus[1].header, fobj=hdus)
        corners = w.calc_footprint(center=False)
print(calls)
```

Use the main thread and Astropy 7.2.4. The scope temporarily replaces the
initializer and restores it at exit. Only its owning context dispatches.
The Rust scanner prepares two distinct byte streams and optional SIP arrays.
Astropy still verifies the original Header and handles fixes, WCSLIB
parsing, transformations and unsupported inputs. No WCS or matrix is reused.
Unknown keywords, nonstandard values, lookup tables, inconsistent SIP and
axis selection options delegate. The [test suite](../tests/test_wcs_headers.py)
and [measurements](benchmarks/development304/REPORT.md) distinguish
constructor work from the cost of a complete image pipeline.

## Transform methods

The transform optimizations target the numerical hooks behind `all_pix2world` and `all_world2pix`.
This retains the reference's Nx2 and broadcast x/y argument forms, origin
coercion, `ra_dec_order` handling, container shapes, malformed-argument errors,
and inverse-iteration controls. High-level `pixel_to_world` and `world_to_pixel`
can inherit a native inner call while constructing the same reference coordinate
objects. Legacy `wcs_pix2world` and `wcs_world2pix` remain reference calculations.

## Candidate native domain

Every condition below must hold. Otherwise the original call uses Astropy:

* Astropy 7.2.4, whose serialization field inventory is currently validated.
  Other supported Astropy installations retain reference transforms.
* Exact local `WCS` class with an ordinary reference `Wcsprm`, two axes ordered
  `RA---TAN`, `DEC--TAN`; no SIP, lookup-table, detector or other distortion.
* WCSLIB-validated degree units, default native pole/orientation (`lonpole=180`,
  projection native longitude zero, native latitude 90), no PV/PS parameters or
  projection offset, standard TAN radius `180/pi`.
* WCSLIB serialization contains no distortion-model keyword families. DSS/WAT
  plate models can report TAN with `has_distortion=False` and empty PV/PS lists;
  those flags alone are insufficient. Metadata inspected by serialization must
  have finite non-sentinel values or canonical positive NaNs, so admission does
  not change otherwise preserved NaN payloads or WCSLIB sentinel values.
* Reference longitude in `[0,360]`, reference declination in `[-80,80]` degrees.
* At least 8,192 rows after reference argument conversion; finite float64 inputs
  of either byte order, origin 0 or 1, standard NumPy floating point error policy.
  Integer/float32 inputs, nonfinite values, small batches, unsupported policies
  and invalid arguments retain the original implementation.
* Finite linear coefficients with maximum absolute element ≤1 degree/pixel.
  For matrix `M`, the conservative scale proxy
  `abs(det(M))/(2*max(abs(M)))` must be ≥1e-5 degree/pixel for forward operations,
  and ≥1e-4 for inverse operations. The conditioning proxy
  `max(abs(M))**2/abs(det(M))` must not exceed 100. These are conservative dispatch
  restrictions, not limitations of Astropy or of the TAN projection itself.
* Native projected x/y lie within ±10 degrees. Inverse points must be on the
  front, comfortably conditioned hemisphere, with the tangent denominator ≥0.95.
  Longitudes/latitudes near presentation cuts or output poles and other sensitive
  points reject the speculative native result and delegate the complete call.

Those geometric restrictions are checked without changing the physical model.
The Rust function returns `None` for unsupported points and the wrapper replays
Astropy on the original arrays; it does not invent NaNs, suppress a reference
`NoConvergence`, or silently extend the native domain. A failed captured C
initialization is propagated once rather than suppressed and retried. Distorted inverse iterations,
including convergence diagnostics, always remain reference work.

## Mutable parameter state and numerical method

Each candidate call initializes the actual mutable WCSLIB parameter object with
`.wcs.set()` and snapshots its current coefficients. There is no persistent
matrix/result cache. PC×CDELT, CD and WCSLIB-normalized linear representations
are read using `get_pc()` and `get_cdelt()`, with the current `crpix`. Celestial
orientation and projection radius come from the initialized `cel.euler` and
`cel.prj` state. Unsupported orientations delegate rather than assuming a
conventional header overrides the actual WCSLIB state.

The working source corrects an admission defect found with actual DSS plate
headers. It checks the current serialized model on every eligible call, including
after replacement of `wcsprm`. The check reads fixed 80-character FITS keyword
slots, not comment/value text, and rejects CPDIS/CQDIS, DP/DQ and related models.
It first checks the exact numeric fields normalized by Astropy's serializer;
noncanonical NaNs and the WCSLIB UNDEFINED sentinel take the reference
path. A captured warning-free CDELT getter avoids invalidating global warning
registries. This uses model/state evidence rather than a finite grid of test points.

For the accepted ordinary tangent orientation, the forward algorithm applies
the exact linear pixel-plane map followed by the gnomonic inverse:

```
[X,Y] = M * (pixel + 1 - origin - crpix) / r0
D = cos(delta0) - Y*sin(delta0)
alpha = alpha0 + atan2(X,D)
delta = atan2(sin(delta0) + Y*cos(delta0), hypot(X,D))
```

Here the sine/cosine orientation coefficients and `r0` are read from WCSLIB.
The inverse uses the corresponding tangent-plane equations and the inverse
linear matrix. These are full TAN equations, not a small-angle approximation or
an affine fit to sample world coordinates. The fused Rust implementation avoids
intermediate native spherical rotations in the supported special case. Astropy
already uses compiled WCSLIB; performance must be measured rather than inferred
from the use of Rust. Exploratory profiling showed the reference compiled
transform dominating the selected vector fixture, so wrapper-only optimization
would not by itself explain a substantial gain.

Source 0.9.1 preserves Astropy's floating-point operation order for the origin
adjustment: origin 0 adds one to each input coordinate before subtracting CRPIX;
the inverse adds CRPIX before subtracting one. Combining those offsets is not
equivalent in floating-point arithmetic. A new native-route regression uses the
float immediately below `2**26`, a reference pixel of `2**26`, and both origins.
The former expression produces an error of about 1.86e-9 degrees in that
fixture, exceeding the existing 1e-10-degree tolerance. The regression compares post-call input
bits. This establishes a specific rounding counterexample and its correction;
the uniform error-bound obligation below remains unresolved.

Before native entry, Python normalizes valid buffers to aligned, contiguous,
native-endian float64 storage. Rust checks dimensions/state and uses the shared
`owned_f64` helper before releasing the GIL. Calculation reads owned snapshots
and returns new output storage. Conversion and allocation are part of the public
call. The wrapper copies the native result to match reference owning C-contiguous
NumPy output storage. Non-builtin origin types follow reference coercion and its
specified failures. The numeric kernel does not write caller arrays. The Python wrapper preserves
an important reference side effect: for origin 0, Astropy temporarily adds 1 and
subtracts 1 in an aligned, writable, C-contiguous native-float64 input buffer.
This roundtrip can alter low floating bits near a binade boundary and normalizes
negative zero. The accepted native wrapper reproduces those same array changes;
readonly, strided, unaligned and nonnative-endian inputs follow the reference's
copy behavior and remain unchanged. Origin 1 and inverse calls do not make this
origin-shift mutation. Tests compare candidate and reference **post-call** input
state rather than incorrectly assuming universal immutability. The original
header parameter object and writeability flags are retained. Simultaneous
buffer/parameter mutation is outside the validated domain. The eager API materializes the complete output and is not an out-of-core
implementation.

## Validation and unresolved obligations

The forward empirical comparison target is absolute 1e-10 degrees on **raw
observable** longitude/latitude values, without a modulo comparison that could
hide a 0/360 presentation change. The inverse target is absolute 2e-7 pixels,
with zero relative tolerance so large pixel values do not conceal errors.
These are explicit numerical contracts, not bitwise identity or analytically
proved error bounds. Small differences in WCSLIB/Rust degree trigonometry and
rounding remain an obligation, especially near projection singularities and
small pixel scales. Domain restrictions reduce that risk; they do not prove a
uniform worst-case floating point bound over all headers and inputs.

`tests/test_wcs.py` differentially checks PC/CD headers, origins, broadcast
forms, random physical headers, state changes, units, projection/pole/cut
fallback, invalid/NaN points, unsupported dtypes, exact errors/warnings and SIP
inverse convergence diagnostics. Copy, pickle, celestial sub-WCS, header/FITS
metadata and inherited high-level calls are also checked. Explicit dispatch
assertions distinguish a tested native path from a reference-only success.
The supported version range still depends on private Astropy numerical hooks;
new versions, platforms and numerical libraries require renewed validation.

Working source 0.9.2 declines speculative forward latitudes within
`1e-7` degrees of zero and inverse pixel outputs within `1e-6` of zero. An
ordinary TAN reference-point fixture at declination zero exposes why: WCSLIB's
exact-angle branches can produce exact zero while its stored Euler sine/cosine
coefficients leave a small nonzero residual in the Rust formula. The complete
original call handles these batches; the candidate does not round small values
to zero. The reference inverse at CRVAL can retain tiny nonzero residuals;
regressions preserve those original bits rather than imposing mathematical
zero. The initial inverse zero assumption failed and remains in the retained
old-wheel run; its two forward cases independently expose the candidate gap.
New regressions compare raw output bits, post-call input bits and the
fallback route for both origins/directions. The native origin-order regression
uses declination 45 degrees to keep testing arithmetic on an admitted native path. These
are witness-based restrictions, not an all-domain exact-zero or floating-point
proof. This working correction is not present in the frozen 0.9.1 wheel.

The [DSS/state regression audit](parity-audits/wcs-distortion08/README.md) records
the original failures and corrected Python 3.11/3.12 checks. Old performance
reports retain their original code and do not measure these added guards/copies.
Future acceleration of distortion models, swapped axes, arbitrary projections,
very small scales, integer/float32 batches, scalar calls or broader fields needs
its own measured benefit and differential contract.
