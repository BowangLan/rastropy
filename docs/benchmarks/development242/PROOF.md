# Exposure-stack clipping · equivalence and outstanding obligations

The reference is Astropy 7.2.4, NumPy 2.5.5 and CCDProc 2.5.1 on
CPython 3.12.16, Linux x86-64. The [Astropy API](https://docs.astropy.org/en/stable/api/astropy.stats.SigmaClip.html)
describes the user interface. The installed version's
[Python implementation](https://github.com/astropy/astropy/blob/v7.2.4/astropy/stats/sigma_clipping.py)
and [compiled algorithm](https://github.com/astropy/astropy/blob/v7.2.4/astropy/stats/src/compute_bounds.c)
control the actual comparisons. The standalone and original-class routes
share [one adapter](../../../src/rastropy/_sigma_axis.py) and
[one Rust implementation](../../../rust/src/sigma_axis.rs).

## Domain and observables

The [usage contract](../../sigma-clip.md#exposure-stacks) gives the
dimensions, dtypes, thresholds, iteration limits and accepted callbacks.
Use the default NumPy error policy and 8,192 buffer setting, round to
nearest-even, masked hardware exceptions and gradual underflow. Assume
normal, unchanged libraries, callbacks, global variables, descriptors,
error policy and allocator behavior. The guards check selected identities,
source code, runtime settings and types. They cannot authenticate an
arbitrarily patched interpreter. Assume valid array descriptors, available
memory and stable input storage throughout a call. The new binding holds
the GIL while borrowing the input. That does not exclude a concurrent
native writer. No result, mask or bound is cached across calls.

* **Named mean/std.** Accumulate in binary64, including when the source
  is binary32. For every exposure stack, keep values on both endpoints.
  Retain the last evaluated bounds, drop the leading dimension and leave
  the instance's previous bound fields and iteration count alone.
  Compare every original sample to the final bounds for the public mask.
  In unmasked mode, `copy=False` assigns NaNs in place and can raise on
  read-only data. Masked output uses Astropy's NumPy constructor.
* **Function pairs.** The three exact NumPy pairs accept only one pass
  on finite binary64 data. Broadcast bounds through a singleton leading
  dimension and store them on the instance before materializing output.
  Record one iteration. The masked reducers produce MaskedArray bounds
  with their own all-false masks. The other two pairs produce ndarray
  bounds. When returning bounds, the tuple refers to those same objects.
  Even with `copy=False` the unmasked result of this path is a private
  copy. For a shared masked result, keep the intermediate masked view.
* **Fallback.** Partial numerical results never reach Python. A rejected
  magnitude, nonfinite sample, unknown function, changed supported
  binding, grow request, invalid axis, unsupported layout or empty
  population before another pass re-enters the original implementation.
  Public shape checks and the exceptional paths in Astropy still apply.
  The [scope](../../../src/rastropy/_sigma_scope.py) restores all intact
  descriptors even when one has been replaced externally. Replaced
  descriptors are left untouched and cause a RuntimeError. Prior aliases
  of the public functions continue to work. A saved private wrapper
  delegates when its scope is no longer active.

## Numerical argument

A C-order cube with `P` trailing positions stores sample `j` of position
`p` at `j * P + p`. Each 512-position tile spans a disjoint range of
positions. In each lane, evaluate a sequential sum starting at positive
zero, divide by the number of frames, then sum squared residuals in the
same order. Divide by the number of frames again and take the square
root. Use two separate multiplications by the lower and upper
multipliers and a subtraction or addition. The mean is rounded before
use in the residuals. No reciprocal approximation, reassociation or
fused multiply-add is requested.

This matches the loop order of the pinned C algorithm for the named
mean/std pair. It relies on NumPy's slow-axis reduction order for the
three callable pairs. The trailing dimension product is at least 1,024,
so this axis is strided across many positions. A change to NumPy's
reduction tree, optional accelerator, compiler behavior, handling of
signed zero or scalar coercion would need renewed validation. The
implementation rejects an unknown numeric profile.

On later named passes the only positions needing work are those where
at least one sample was removed. For unchanged sets the mean and
population deviation recomputed in the same order must be identical.
For changed sets, stable compaction writes retained observations to
increasing slots in frame order. Inductively each new pass sees the
same ordered samples as the C loop. A changing pass removes at least
one element, so `n+1` passes suffice for unlimited clipping including
a final unchanged pass or fallback on an empty population. A rejected
sample does not contribute again to the reductions. The final mask
can still include it if the interval widens.

Every admitted nonzero binary64 magnitude is at least 10⁻¹⁰⁰ and at
most 10¹⁰⁰. Binary32 normals convert exactly and lie within those
limits. The initial grid is at least as coarse as 2⁻³⁸⁵. Correctly
rounded additions of multiples of this grid remain on it because
coarser floating spacings are integer multiples of it. With at most
64 frames, the smallest nonzero mean has magnitude at least 2⁻³⁹¹.
It lies on a grid no finer than 2⁻⁴⁴³. A nonzero squared residual
is therefore at least 2⁻⁸⁸⁶ and the variance at least 2⁻⁸⁹². The
smallest nonzero scaled deviation is at least 2⁻⁴⁶⁶. Even a subsequent
subtraction on the corresponding grid cannot produce a subnormal.
Above, an input ceiling of 2³³³ gives a squared-residual sum of at
most 2⁶⁷⁴, far below binary64 overflow. This reasoning assumes basic
IEEE operations with the specified rounding and no excess precision.

## Independent image check

The [oracle](oracle.py) reads the primary header and big-endian signed
16-bit payload of each hashed file with the Python standard library
and NumPy. It reconstructs ADU counts with an offset of 32,768.
No astronomy package or native extension is imported. In each group
of six let `S` be the integer sum and `Q` the sum of squares. The
two-sigma cut rejects exactly when

```text
(6 x − S)² > 4 (6 Q − S²).
```

This follows by multiplying the variance identity by 36. All integer
intermediates fit signed 64 bits. Two rejected observations would
contribute more than eight times the variance to a sum equal to six
times the variance, which is impossible. Constant pixels reject none.
The oracle separately computes the binary64 mean, deviation and bounds
in frame order. It checks all non-ties against the integer decision
and records any disagreement on ties. Across the full detector,
[7,057 nonconstant boundary samples](raw/oracle.json) and one constant
pixel yielded no divergent decisions. It computes the mean of retained
samples, their population deviation divided by the square root of
their count, and the expected all-false output mask. Comparisons cover
every byte of each plane by SHA-256, assuming collision resistance.

## What is machine checked

The [solver](proof.py) requires satisfiable premises before rejecting
the negation of each local claim. [Z3 checked 17 claims](raw/proof.json).

| Claims | Subject |
|---:|---|
| 4 | Flattened index and tile bounds, safe compaction position under the count invariant, finite pass budget |
| 3 | Complement of the closed interval, ties retained and a constant center |
| 4 | Six-frame variance and rejection identities, one-rejection limit, integer range |
| 3 | Exponent inequalities under the analytic bounds above |
| 3 | Signs of exact zero under addition, multiplication and square root |

The solver does not prove the full loop invariant, the floating-point
grid argument, equivalence to NumPy or compiled code, dispatch,
aliasing or failure behavior. Those remain reasoning and testing
obligations.

## Empirical evidence and limits

* [163 new tests](../../../tests/test_sigma_axis.py) compare raw data,
  mask, dtypes, strides, owner chains, writable flags, serialized
  outputs, source mutations, returned-bound aliases and subsequent
  object reuse. Cases include opposite signs, one-ULP endpoint
  neighbors, cancellation, unaligned and swapped storage, promoted
  warnings, read-only failures, thread and context isolation and
  external method replacement.
* The [installed-wheel sweep](stress.py) covers all **335,916** ordered
  sequences of lengths 2 through 7 from `−3, −0, +0, 1, nextafter(1,+∞), 9`
  per precision. It also compares 2,063 positions at each depth 2–64,
  including a partial tile and unrestricted iteration for the named
  pair. These [hashes](raw/stress.json) describe finite observations.
  Most floating-point bit patterns and threshold choices are untested.
* [Upstream tests](raw/upstream.log) exercised 21 native global calls
  and no eligible stack calls. The [survey gate](raw/gate.jsonl)
  separately confirms two native calls for each smaller case and seven
  on the full detector, one standalone and six inside CCDProc. Timed
  calls do not collect traces. The separate stock worker imports no
  Rastropy module. The measurement worker includes the installed wheel
  in all roles and enters its reversible scope only for the Rust roles.
* The [first focused run](raw/before-inventory/focus.log) caught a
  missing native buffer registration. The [parallel full run](raw/before-inventory/complete.log)
  was interrupted after 1,979 passes. I added unaligned float32 and
  float64 probes to the [buffer inventory](../../../tests/test_native_buffers.py)
  and reran both suites with the identical wheel. The verifier checks
  that this is the only test file that changed between runs.
* Private descriptor identity, addresses, tracebacks, intermediate
  warning-filter internals, asynchronous interruption, out-of-memory
  failures, foreign writes and all hardware status flags are outside
  the equivalence claim. In particular the [previous time-series
  cleanup failure](../development241/PROOF.md#exception-cleanup-state)
  remains unexplained by this work.

## Time-series state

The [completed project run](raw/complete.log) had **16,977 passes,
389 successful subtests, 11 warnings and two failures**. Both failures
came from line 98 of [the time-series guard test](../../../tests/test_guard_ambient.py),
in the legacy and pipeline modes. Comparing the state before and after
the guard, the first differing byte of the key was offset 22, zero
instead of 0x10. The guard and its test are unchanged since development241.
These tests make no CCD clipping calls. The clean-suite condition stopped
the initial request to start measurement. After confirming the scope of
the failures, the separate CCDProc study proceeded with its predeclared
reference comparisons, inputs and measurement plan unchanged. The
[clean-suite check](raw/strict.log) still fails.

The [state diagnostic](ambient.py) uses the unchanged guard and the
same nonzero history fixture. For each of the three guard modes and
512 iterations it shuffles three operations. After setting up the
fixture, it calls the guard, restores the just-captured state, or takes
a fresh capture directly. It compares the prepared state to the first
post-operation capture and also to a second consecutive capture.
[The checker](ambient_check.py) validates order and reports
[the differences](raw/state.json).

| Wheel | Guard changes | Direct capture changes | Restore and capture changes | Setup failures |
|---|---:|---:|---:|---:|
| [Previous](raw/ambient241.json) | 4 / 1,536 | 1 / 1,535 | 0 / 1,536 | 1 |
| [Current](raw/ambient242.json) | 5 / 1,536 | 1 / 1,536 | 0 / 1,536 | 0 |

All first-capture differences were within offsets 22–33 of the serialized
key, in the x87 history region. None coincided with a thread switch
reported by `getrusage`. No consecutive post-operation captures differed.
The direct case demonstrates that these bytes can change without
invoking the guard. We cannot assign a cause to the failed assertions
or exclude a defect in the guard. Complete preservation of this state
remains an open obligation.

### When does the state change?

A [second diagnostic](guard_phases.py) used the same development242
wheel, original unmodified guard and two copies of its Python source
in isolated namespaces. In each copy the original authentication and
restoration calls remain in place. The first copy retains the guard's
own saved state object after restoration. The second also captures a
state immediately before and after the restore call. All comparisons
serialize the held objects only after the final capture. The readback
is a separate call and cannot observe the exact instant of restoration.

The [raw records](raw/phases.json) contain 1,024 shuffled rounds for
each of three scope modes. The [checker](guard_check.py) validates
the schedule and the full 46-byte images. [No setup failed](raw/phases-check.json).

| Guard | Trials | Before vs final | Before vs saved | Saved vs final |
|---|---:|---:|---:|---:|
| Original | 3,072 | 9 | unobserved | unobserved |
| Retain saved state | 3,072 | 6 | 6 | 0 |
| Retain and read back | 3,072 | 8 | 5 | 3 |

In the last row, five changes were already visible when the guard
captured its entry state. That saved image then matched both readback
and final state in all five. In 262 trials the pre-restore image
differed from the saved one. Of those, 261 matched the saved image at
readback. One still differed. Two more changed between readback and
final observation. Every observed difference was confined to x87
history. The extra captures and reference lifetimes can change
timing. These observations localize changes in the instrumented
copies only. They do not diagnose the original two suite failures or
justify discarding bytes, retrying guards or relaxing comparisons.
