# Detector noise and cosmic ray masks

[Reference](https://github.com/astropy/ccdproc/blob/2.5.1/ccdproc/core.py)
· [Rust](../../../rust/src/ccd.rs)
· [Deviation adapter](../../../src/rastropy/_ccd_deviation.py)
· [Median adapter](../../../src/rastropy/_ccd_median.py)
· [Solver](prove.py)
· [Differential tests](../../../tests/test_ccdproc_noise.py)

## Scope of the claims

Assume the unmodified [locked consumer](../development267/consumer/uv.lock)
on Linux x86-64 with CPython 3.12, Astropy 7.2.4, CCDProc 2.5.1, SciPy
1.18.1 and NumPy 2.5.5. Use a synchronous main-thread scope and stable
bindings, memory, error policy and floating-point environment. The
native guards check the CPU floating-point controls, normal rounding,
layout and values. Use ordinary CCDData and Quantity objects, metadata
and logging handlers. The supported domain excludes custom descriptors,
concurrent mutation, thread races, changed library internals, observing
local variables, stack inspection, tracing, allocation failures, and
callbacks that change floating-point or library behavior mid-call.
An alias imported before entry may still call the original. The adapters
temporarily change module attributes. They preserve the reference
signature for inspection and restore bindings on exit.

The solver checks 15 local statements over integers and reals. It checks
each domain for satisfiability and requires the negation of the claim to
be unsatisfiable. It does not interpret Rust, Python, LLVM or SciPy.
The following arguments connect these statements to the implementations
by inspection. Empirical tests are separate.

## Noise plane

CCDProc checks arguments and units and converts scalar values before the
numerical block. The wrapper uses the pinned CCDProc source and original
metadata decorator. It checks the function identities and code, source
hashes and defaults, then compiles one function with a branch at line
371. Unoptimized CPython is required here. The reference branch executes
the original arithmetic on refusal. The accelerated branch retains the
warning at its original source line, the CCD copy, the uncertainty setter
and the return. CCDProc logs on every call with `disregard_nan=False`,
even for nonnegative pixels.

Accelerate only aligned contiguous native float64 planes, 4,096 through
16,777,216 pixels. Magnitudes must be zero or in [2⁻¹²⁸, 2¹²⁸).
The gain is positive in [2⁻³², 2³²), and the absolute read noise is
zero or in that interval. Evaluate the scalar square with the original
Python float exponentiation. Form each signal by multiplying gain by
the pixel. Replace a negative result with zero if requested or a quiet
NaN otherwise. Add the variance, take the square root and divide by
gain. Retain separate roundings. Assignment of the resulting plane to
StdDevUncertainty still runs through Astropy.

For finite products, nonzero magnitudes are bounded by 2⁻¹⁶⁰ and 2¹⁶⁰.
The admitted variance is zero or between 2⁻⁶⁶ and 2⁶⁶. A positive sum
is in [2⁻¹⁶⁰, 2¹⁶²]. Its square root is in [2⁻⁸⁰, 2⁸¹]. These bounds
are exactly representable. Monotonic round-to-nearest keeps the rounded
results inside them. The final nonzero finite quotient is normal.
Either sign of zero survives the negative test. The variance is positive
zero for zero read noise, so adding it yields positive zero.

This argument assumes the locked NumPy power loop for exponent 0.5
gives the same square root as Rust, and matching NaN propagation,
rounding, and scalar conversion. These are **empirical obligations**.
The new arithmetic finishes before the log and copy. The input plane
is read before the log on both paths and the CCD copy follows it.
A test exercises a handler changing pixels at the warning. A handler
changing rounding or inspecting intermediate values could tell the two
apart. The counter records production of the plane even if a later
metadata operation raises.

## Mask and replacement

Keep the [median contract](../development287/PROOF.md) including at
least 256 pixels and odd square sizes 3 through 15. The new residual
path additionally requires aligned contiguous float64 image, median and
error planes with equal shape, bounded magnitudes as above and nonzero
errors. Compute `(image - median) / error > threshold` in that order.
Use the rounded difference even at one-ULP thresholds. All admitted
pixels are multiples of 2⁻¹⁸⁰. A nonzero absolute difference is bounded
below by that value and above by 2¹²⁹. Division by any accepted error
cannot underflow or overflow. Thresholds are ordinary int or float
values satisfying both the Python and native bounds. Rejected residuals
use the existing NumPy/SciPy path after a supported median.

For a positive growth width n ≤ 127 let L = floor(n / 2) and
R = n − L − 1. A centered maximum at x observes [x − L, x + R].
L is either R or R + 1. At an axis of length d, a single reflection
sends negative i to −1 − i and high i to 2d − 1 − i. The solver
shows both images lie inside the clipped interval. When a second fold
is possible the clipped interval covers the whole axis. Every in-range
sample occurs unchanged. Duplicates cannot affect a boolean OR. This
establishes equality with clipped windows, including even widths and
axes shorter than the filter. OR over a rectangle separates into OR
over each row followed by OR down each column.

* The row scan consumes through x + R before writing x. If the last
  true index is i, a hit remains precisely while x < i + L + 1.
  The exclusive end is zero before any hit. A new hit at x + R
  sets the end to x + n. The prefix consumes up to R pixels, the
  main loop handles available lookahead and the suffix admits no hits.
* For a column, the remaining lifetime after reading p is
  max(0, n − age) for the most recent hit. It starts at zero, resets
  to n on a hit and decreases with saturation on a miss. The solver
  checks the induction step and equivalence of a positive counter to
  membership at p = x + R. Missing rows at the end are misses.
  When both radii cover every row, one OR over all rows suffices.
  No pass overwrites an unread element. Counters fit in a byte.
  Indices fit in usize on the admitted 64-bit profile.
* Widths 0 and 1 leave the mask unchanged. Return an independent copy
  or replace flagged pixels with the matching median for `rbox == mbox`.
  This retains the [SciPy masked input assumption](../development267/PROOF.md).
  CCDData recursion still handles mask merging and object creation.

## Empirical coverage and gaps

The Rust test compares every binary plane for six small shapes against
an explicit two-axis reflection oracle for widths 1 through 10. Python
tests compare direct and public calls, flags, strides, bytes, ownership,
parent pointers, masks, metadata, warnings, log sites, failure types
and arguments, scope counters and restoration. They cover strict and
disabled modes, odd and even widths up to 127, invalid shapes, threshold
neighbors and exceptional values. The [benchmark](METHOD.md) uses
stock CCDProc in a different process. The guide and real reduction
observers include log content. The isolated deviation timing observer
hashes data, uncertainty, state and warnings, without capturing logs.
These are finite observations. They do not exhaust the supported domain,
prove all warning sequences or establish interchangeability across
dependency versions, CPUs, or arbitrary third-party extensions.
