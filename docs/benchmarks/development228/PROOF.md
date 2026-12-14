# What is equivalent, and under what assumptions?

The public contract is [documented here](../../solar-geometry.md). The
executable reference is Astropy 7.2.4 with pyerfa 2.0.1.5 and NumPy 2.5.5
on CPython 3.12.16, x86-64 Linux. The two native entry points are private.
The Python scope selects them on plain, initialized Astropy objects. All
claims below distinguish an algebraic argument from observations about
that specific installation.

## Model results

[prove.py](prove.py) reads the archived Rust source and produces
[MODEL.json](MODEL.json) using Z3 4.15.4. Seven counterexample queries
were unsatisfiable and four intentionally weakened controls were
satisfiable. These are checks on a small model. No compiler, framework
or complete Python program has been formally verified.

| Obligation | Conclusion | Remaining assumptions |
| --- | --- | --- |
| Three matrix rows | The parsed finite dot expression and the three row slices have the same operation tree as three reference steps per row, starting at positive zero. | Each multiply and add behaves as the same arbitrary binary function in each implementation. Evaluation order is preserved. |
| Single-turn quotient | For P > 0 and −P ≤ d < 2P, q chosen from −1, 0, 1 satisfies qP ≤ d < (q+1)P. The input d has already been rounded. | The solver uses real inequalities. Signed zeros, division implementation and final floating arithmetic require separate reasoning. |
| Memory spans | For 1 ≤ n ≤ 2^26, index i < n, i ≥ 0 and strides 8 or 24, the scalar read and 24-byte row write are in their declared spans, each below 2^31 bytes. | Allocation, actual backing storage, type, lifetime, strides and absence of concurrent writes must be valid. |
| Negative controls | Deleting the initial add can distinguish each row. Extending the upper boundary to 2P permits a quotient of 2. | Satisfiability in the uninterpreted arithmetic model alone does not identify a hardware counterexample. |

[ERFA's matrix product](https://github.com/liberfa/erfa/blob/v2.0.1/src/rxp.c)
motivates the reference recurrence. The positive-zero seed matters for a
row of negative-zero products. With bounded finite magnitudes, every
product is at most 2^800 in magnitude and three such terms cannot overflow
binary64. The code allows subnormal operands. This argument needs ordinary
gradual underflow, default rounding, no reassociation and no fused operations.
For a triple containing quiet NaNs, the Rust route requires identical NaN
bits for every missing value in that triple, then writes that pattern to
each output. Actual payload propagation is an empirical property of the
tested build. Infinity, signaling NaNs and mixed payloads delegate.

The public transform checks for plain components, consistent units,
known bindings and a registered multiplication helper before the kernel.
The kernel checks shape, alignment, strides and separation from its output.
A late rejection can write only to a private destination, which is
discarded. The input remains read-only. Astropy constructs the result and
its views. Aliasing, units and lazy registration are tested observations.

## Wrapping argument

Let U be the upper limit, L = U − P, and d the binary64 subtraction v − L.
The first pass rejects unsupported values before any writes. If no finite
value needs a change, even negative zero stays untouched. Otherwise each
element is processed independently. The original
[Astropy implementation](https://github.com/astropy/astropy/blob/v7.2.4/astropy/coordinates/angles/core.py)
subtracts the turn count times P and then corrects upper and lower
roundoff in that order.

For the finite single-turn domain consider the
[NumPy divmod algorithm](https://github.com/numpy/numpy/blob/v2.5.5/numpy/_core/src/npymath/npy_math_internal.h.src#L530-L582).
Assume binary64 arithmetic with correctly signed truncating remainder.

* For −P < d < 0, the remainder is d. The truncating quotient is zero
  and the remainder sign causes a decrement to −1. At −P the quotient
  is already −1 with zero remainder.
* For 0 ≤ d < P the remainder is d and the result has zero magnitude.
  The sign is copied from d/P, including −0. This explains the native
  signed zero adjustment.
* For P ≤ d < 2P the remainder is d − P. The subtraction is exact by
  Sterbenz's lemma. Removing that remainder yields exactly representable
  P, hence quotient 1. At P the remainder is zero.
* The quotient times P is exactly representable in each branch.
  With identical rounded operations the two correction comparisons and
  updates agree. Quiet NaN payloads surviving reference arithmetic are
  checked empirically. This is a conditional argument for the scalar
  algorithm and leaves compiler and platform-specific ufunc details open.

The corrected guard inspects scalar bytes before unit conversion. Positive
native binary64 encodings are monotone, so the unsigned interval
0x3ff0000000000000 through 0x4140000000000000 selects [1, 2^21].
Every supported combination of canonical 180° or 360° in the three units
fits inside it. Conversions between those units on that interval remain
normal and finite. The exact converted upper-limit comparison still applies.
Other scalar encodings, including all NaNs and infinities, delegate before
arithmetic on the limit. This avoids converting an extreme value twice.

## Empirical observations

* The [Rust suite](raw/rust.log) passed 161 tests, including signed zeros,
  cancellation, NaN bits, no partial wrapping and all integer-degree
  inputs in both single-turn domains.
* The [public tests](../../../tests/test_geometry.py) compare value bytes,
  dtype, shapes, strides, flags, base type, units, component storage,
  differentials, input state, warning categories and messages, exception
  types and messages. Cases include one-ULP neighbors of edges, subnormals,
  read-only arrays, views, mixed units, matrices, subclasses, invalid
  buffers and both in-place and returned results. Scope tests cover nested
  entry, aliases, an independent context, a worker thread, explicit backend
  selection, foreign replacements and exceptional exit.
* [80 scalar-limit regressions](../../../tests/test_geometry_limits.py)
  exercise copied and in-place calls, warning capture and promotion to
  exceptions, two target units and ten scalar fixtures. The corrected
  [focused run](corrected/focus.log) passed 563 cases including those 80,
  all 347 geometry cases and 136 native buffer tests. The [separate stress
  program](stress.py) compares every output bit of 128 rotations of 15,000
  vectors, six randomized half-million-element angle calls and six boundary
  sweeps. The [record](raw/stress.log) has zero differences.
* Five unedited Astropy coordinate test modules passed 446 cases and
  produced 34 warnings per role. All 741 angle and 19 transform calls in
  the traced test bodies delegated. These tests validate fallback and scope
  compatibility. The large-array suites and gallery provide native coverage.
* The [workflow gate](gallery.py) checks all 28 statement boundaries for
  names, available map digests, warning count increments and balanced solar
  contexts. It also checks restoration of the two methods, frame graph
  edges, WCS mapping lists and custom CTYPE mappings. Final observations
  include map and array classes, layout and value bytes, ordered metadata
  with types and string values, masks, units, uncertainty type, time and
  WCS representations, labels, axes, RGBA bytes, and ordered warning
  categories and text. Identical snapshots include one FITS VerifyWarning
  about BLANK and six formatting RuntimeWarnings.
* The [independent verifier](verify.py) reloads all five recorded arrays.
  It checks NaN counts, the input and unscreened reprojection against the
  earlier [reference checkpoint](../../prototypes/sunpy-original156/blobs/3208caf077ae658d26e4f0ff70c3a8cb1ca4ef8a1eff21eaf23bc1f4420a2e6b),
  WCS type, dates, five-day shift, axes and image sizes. A separate
  [FITS read](input.py) reproduced the [source map bytes](raw/input.log).
  A [shadow run](shadow.py) compares the two implementations on the
  reference trajectory for every call with at least 1,000 elements. Its
  [248 records](raw/shadow03/calls.jsonl) cover the large arrays actually
  encountered, including 33 rejected rotations.

## Failures and remaining obligations

The [first geometry test](raw/test1.log) incorrectly required an empty
array to share occupied memory with a view. The assertion now applies
only when there are elements. Two preliminary shadow runs emitted 160
extra warnings by formatting angle limits for the recorder. Switching
the observer to hexadecimal values removed that effect. The verifier
checks all other recorded fields against those attempts.

The [first suite](raw/complete.log) identified a missing shared inventory
entry for each new Rust binding and an intermittent difference at byte 22
of the legacy time-series guard's x87 state. The [inventory retest](raw/inventory.log)
passed the buffer checks and still showed the guard issue. The strict
guard assertion was retained. The [first full rerun](raw/retest.log)
passed 13,717 tests and 389 subtests on CPU 1. Only the shared buffer test
module changed between the two test archives.

[3,072 additional trials](raw/ambient.json) found 4 guard differences and
92 integer-loop differences in 768 trials per mode, plus one loop setup
failure. Empty and explicit-restore controls matched every time. Every
observed difference was in the stored history field range. This is
consistent with host sensitivity. A contribution from the library cannot
be excluded. These observations concern time-series admission outside
the new geometry code.

An [initial limit fixture](corrected/limits-initial.py.txt) used an
unsupported Quantity serialization method. After fixing that fixture,
the [first wheel](corrected/before2.log) failed 12 warning comparisons and
four routing checks. The original probe could convert a limit before a
later fallback converted it again. The correction restricts native scalar
limits and delegates before unsafe conversions. Both build histories
and their measurements are retained separately.

The [corrected package's full suite](corrected/complete.log) had
**13,796 passed, 389 subtests passed and one failure**. The default
time-series guard differed at state byte 22 after the guard returned.
An [isolated run](corrected/isolated.log) had 18 passes and the same
failure in pipeline mode. No assertion was skipped or loosened. A passing
archive audit verifies that these failures were reported accurately.
It does not turn them into passing product tests.

A [second diagnostic](corrected/ambient.py) on the corrected wheel added
thread context-switch counts around fixture setup and each measurement.
The [6,144 records](corrected/ambient.json) showed 13 mismatches in
1,536 guard trials, 309 in 1,536 integer loops, one in 1,536 empty
controls and zero across 1,536 explicit restorations. Ten of the thirteen
guard differences coincided with a recorded switch. Three occurred
without a recorded switch. All differences involved only bytes 22–33
of the stored history. These results cannot assign a unique cause or
establish exact preservation of ambient machine state.

Unverified behavior includes external mutation, hidden caches and
unobserved object state, exact warning origin lines and tracebacks,
introspection during method replacement, hardware exception flags,
errno, non-default rounding, resource failures, other platforms and
arbitrary third-party overrides. No guarantee is made for malformed buffer
owners or data races. Finite examples, solver models and SHA-256
comparisons cannot establish equivalence for every Python program.
