# What the tiled mapping preserves

[Python](../../../src/rastropy/wcs/_grid.py) · [Admission](../../../src/rastropy/wcs/_mapping.py)
· [Rust](../../../rust/src/geometry.rs) · [Drop-in import](../../../src/rastropy/wcs/utils.py)
· [Tests](../../../tests/test_pixel_mappings.py)

## Reference and domain

The public operation is Astropy's [pixel_to_pixel](https://docs.astropy.org/en/stable/api/astropy.wcs.utils.pixel_to_pixel.html).
The [pinned 7.2.4 implementation](https://github.com/astropy/astropy/blob/v7.2.4/astropy/wcs/utils.py)
accepts a wider range of APE 14 objects and broadcasts. For the
[Reproject check](https://github.com/astropy/reproject/blob/v0.21.0/reproject/_wcs_utils.py),
the return value can include copied arrays and NaNs when reversing
the map fails. The candidate retains the reverse projection and
delegates the entire operation on rejection.

Apply the [earlier WCS and frame checks](../development285/PROOF.md)
including the edited representation guard. Only an ordinary undistorted
two-axis RA/Dec TAN or SIN WCS pair with matching ICRS or FK5 J2000
frames is considered. Both axes use degrees. Require Linux x86-64,
Astropy 7.2.4, WCSLIB 8.4, PyERFA 2.0.1.5, NumPy 2.4.6 or 2.5.5,
default NumPy numerical controls, supported floating-point state,
unchanged helper bindings and the expected conversion scales.
Reproject integration additionally requires version 0.21.0.

Coordinates are plain aligned native binary64 C-contiguous NumPy arrays
without dtype metadata. Shapes are identical with rank one or two and
every dimension greater than one. The tiled calculation requires 65,536
through 16,777,216 positions. The optional existing cache can store
original smaller results from 8,192 positions. Input and projected
coordinates must be finite with absolute value at most 100 million pixels.
World longitude must be in [−360°, 720°), latitude in [−90°, 90°].
An out-of-domain point declines the entire tiled calculation.

The scope checks exact Astropy WCS types. The dedicated import also
recognizes exact Rastropy WCS objects, including mixed pairs. In that
case the wrapper selects the Astropy backend for nested operations.
This avoids the separate tolerance-based low-level TAN implementation.
No class is replaced. No scope is opened by the local import. Its module
and function identities differ from Astropy's and the other utilities
are forwarded to Astropy. Use the utility through the Astropy module
inside a scope. A saved earlier alias may bypass it.

## Conditional equivalence argument

1. In the admitted domain the input axes correlate with the two celestial
   axes. Removing broadcast dimensions has no effect. The reference
   stacks the flattened inputs before projection. Blocks copy the same
   row pairs into disposable scratch memory. WCSLIB's in-place origin
   adjustment cannot touch the caller. The inverse call uses
   `Wcsprm.s2p(world, 0)`, the operation reached by
   [Astropy's undistorted inverse](https://github.com/astropy/astropy/blob/v7.2.4/astropy/wcs/wcs.py).
   This assumes WCSLIB computes identical per-row values regardless of
   batch length and that accepted WCS state is unchanged by splitting.
2. ICRS requires no rotation. For FK5 the caller obtains the
   [Astropy precession matrix](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/builtin_frames/fk5.py)
   from the actual frames. Its off-diagonal entries can be nonzero at
   equal epochs. Rust converts degrees to radians and evaluates a unit
   vector, a row-ordered 3 × 3 product starting with positive zero, and
   the two spherical angles. This follows the order in ERFA
   [s2c](https://github.com/liberfa/erfa/blob/master/src/s2c.c),
   [rxp](https://github.com/liberfa/erfa/blob/master/src/rxp.c) and
   [c2s](https://github.com/liberfa/erfa/blob/master/src/c2s.c).
   Assume matching libm, binary64 rounding, unit conversion constants,
   evaluation order and no contraction. Neither libm nor the compiler
   has a formal bit-equivalence proof.
3. On the admitted interval a single turn suffices, with the upper
   endpoint corrected after rounding. Astropy's [whole-array wrapping](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/angles/core.py)
   can change the sign of a negative zero in a different block.
   The kernel therefore rejects that bit pattern in the input longitude
   and in the returned spherical longitude. The regression test puts
   the negative zero and out-of-range angle in separate blocks.
4. Each forward block is copied into the final matrix **before** its
   temporary is reused as reverse input. Both reversed pixel columns
   must be finite and their absolute residuals at most one. Otherwise
   Astropy and Reproject recompute everything, including the reset mask,
   copies and warnings. Returning a subset of good rows would change
   ownership and output layout.
5. The original high-level operation runs on 17 positions spanning the
   grid. This exercises lazy initialization of graph, WCS and time state
   and compares the two output columns bitwise. A mismatch causes full
   delegation. Agreement at sampled positions does not establish equality
   elsewhere or bound an unobserved error.
6. A successful call returns a list of read-only strided views over a
   fresh writable, owned, interleaved NumPy matrix. Caller mutation of the
   base cannot contaminate later results. The optional Rust cache follows
   the [same exact-key, ownership and eviction rules](../development285/PROOF.md)
   and is checked before projection. The cache holds coordinates only.

## Proof and measurement boundaries

[Z3 checks](prove.py) establish nonempty blocks, unique coverage and
bounded offsets for the model of the 32,768-row loop, including a final
singleton. For finite binary64 residuals the strict reset comparison is
equivalent to leaving both values inside the closed interval [−1, 1].
The disjunction rule extends to any number of blocks by induction.
These are checks of mathematical statements. They do not verify the Rust
or Python implementations, WCSLIB, ERFA or the foreign-function interface.

The [seeded exercise](qualify.py) and [unit tests](../../../tests/test_pixel_mappings.py)
compare full bytes, layout, selected WCS state, failures, input snapshots,
warning categories and messages, backend overrides and restoration.
Archive digests assume SHA-256 collision resistance. The guide observes
the [same scientific state as the earlier run](../development285/METHOD.md).
Neither those checks nor finite samples establish universal parity.

Assume standard packages and immutable helper bindings, graph, frame
and numeric state during a call. Use on the main thread with no concurrent
mutation. WCSLIB initialization errors can propagate from inspection.
Edited private caches, custom hooks, unobserved lazy state and warning
registries, traceback locations, floating-point status flags, memory
exhaustion and input changes during native calls remain outside the
argument. An unexpected dependency change that passes the guards or
differences in vectorized trigonometry could still affect unsampled rows.
