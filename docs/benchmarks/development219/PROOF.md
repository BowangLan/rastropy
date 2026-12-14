# Quantity parity and remaining obligations

The oracle is the installed Astropy 7.2.4 and NumPy 2.5.5 combination on
GIL-enabled CPython 3.12.16, x86-64 Linux. The accelerated and reference
calls use the same public class. The [scope](../../../src/rastropy/_quantity_scope.py)
changes two descriptors temporarily. The [collector](../../../rust/src/quantity.rs)
moves values into one NumPy allocation. [Supported inputs and usage](../../quantity-collection.md)
describe the public boundary.

## What follows from the implementation

These are manual arguments under assumptions, with no machine-checked
proof of the Python, NumPy or FFI implementation.

1. **Bounds and placement.** For `n` inputs, each has the same nonempty
   shape of rank 0 through 6. Let `w` be the checked product of its
   dimensions, with the empty product equal to one. Rust requires
   `2 ≤ n ≤ 2,000,000` and `w ≤ floor(32,000,000/n)`. Thus `n w` fits
   in a machine word here. For concatenation at axis zero, multiplying
   the first dimension by `n` cannot exceed `n w`. Scalars never take
   that join. In a stack the new leading dimension has size `n`.
   There are exactly `n` disjoint output chunks of length `w`. For
   `0 ≤ i < n`, `0 ≤ j < w`, position `iw+j` belongs only to row `i`.
   Direct copying preserves each stored bit, including negative zero
   and NaN payloads, before any subsequent scaling. A late rejection
   returns no partial array to the caller.
2. **Lifetime and memory.** Every row retains an owning Python reference.
   Canonical physical dtype identity, equal sizes, C contiguity, non-null
   pointer and address alignment are checked before a typed native copy.
   The destination is fresh, pinned and exclusively borrowed. There is no
   Python callback between the final pointer check and copy. The collector
   holds the GIL. These arguments require truthful NumPy metadata and
   valid initialized buffers with no concurrent mutation, invalidation or
   reallocation. They exclude unsafe stride tricks, malicious C extensions,
   concurrent native writes and allocation failure. No Rust reference
   to the input survives a copy.
3. **Unit assignment.** Each distinct identity gets its position in a
   vector limited to 32. With one identity there is no conversion.
   When the second identity appears at row `i`, the first `i` codes
   are initialized to zero and one code is appended per remaining row.
   Each code fits in a byte. The output unit is the first input unit.
   For accepted mixed units the adapter calls Astropy's scale calculation,
   applies its effective-unity rule, and multiplies each row by the
   corresponding value in the input dtype.
4. **Reordering.** Moving the leading row dimension to axis `a` gives
   the stack's index ordering. For concatenation the neighboring input
   dimension is merged in C order. The merged coordinate is
   `i * input_shape[a] + j`. The adapter also implements the scalar and
   vector promotions for horizontal, vertical and column stacking.
   The ordinary constructor returns a second Quantity view over the
   stacked Quantity, both over NumPy-owned storage. Matching NumPy's
   precise flags, strides and view chain is checked empirically.
5. **Scope ownership.** A single main-thread owner stores the original
   descriptors. It requires unchanged bindings on entry, gates dispatch
   by context, and restores owned descriptors on normal and exceptional
   exit. It refuses reuse or nesting. A foreign replacement survives
   exit and causes an error. Context copies on the same thread may inherit
   an active owner. Other threads delegate. Class reflection can observe
   the two wrappers while the scope is active.

## Floating-point and fallback obligations

Mixed-unit conversion requires ordinary allowed built-ins, rounding to
nearest, a positive Python float scale strictly inside the applicable
range, and bounded finite data. The bit tests admit signed zero and
nonzero magnitudes in `[2⁻⁶⁴, 2⁶⁴)` for float32, `[2⁻⁶⁰⁰, 2⁶⁰⁰)`
for float64. The scale intervals are `(10⁻¹², 10¹²)` and
`(10⁻³⁰, 10³⁰)` respectively. For example 10¹² is less than 2⁴⁰
and 10³⁰ is less than 2¹⁰⁰. Thus a nonzero product lies far inside
the normal range, even allowing for ordinary scale rounding. This
bounds the final multiplication. It does not prove that all Astropy
conversion internals or CPU vector paths round identically.

The version gate, ownership and backend checks keep unsupported calls on
the reference path. Unrecognized options, arbitrary method overrides on
instances, extra instance state, dtype mismatches, out-of-range mixed
values, subclasses, noncontiguous layouts and failed scale checks can
all cause delegation. Some outer operations delegated to Astropy can
invoke a supported NumPy operation internally. This is visible in the
dispatch counters. An unsupported operation may first probe private state
or compute a scale. Fallback equivalence assumes ordinary unmodified
bindings, pure unit metadata, a stable registry and sufficient memory.
Undocumented cache writes, warning source locations, traceback frames,
custom patched unit methods, arbitrary side effects, private internals,
interrupts during descriptor installation and all possible error orderings
remain outside the proof. Unsupported custom state should run with the
scope disabled. The scope needs the Astropy dependency.

## Observed checks

* [Focused tests](raw/focused.xml) passed 355 cases. The [Quantity
  tests](../../../tests/test_quantity_collection.py) include shape,
  dtype, nonconstant axes, units, output buffers, masks, equivalencies,
  nonfinite inputs, exception handling, foreign replacements and scope
  ownership. [Benchmark tests](../../../tests/test_quantity_benchmarks.py)
  exercise workloads and their controls. The [Rust log](raw/cargo.log)
  records 142 passes. The [qualification run](raw/qualify.xml) passed
  960 checks on a provisional tree before admitting the rebuilt binary
  to the existing MAD status list. These counts overlap other suites.
* [Generated trials](differential.py) compare the reference with auto and
  forced-reference modes for 2,048 deterministic inputs. Each observation
  records exception type and message or the ndarray base chain, class,
  dtype, shape, strides, flags, unit identity, instance key names and
  element bytes. Warning category and message order and input snapshots
  are checked. Of the automatic calls 1,248 returned through Rust, 293
  returned via delegation and 507 matched exceptions. Forced-reference
  calls matched 1,541 returns and 507 failures. See [the counts](raw/differential.json).
* [Ordered pairs](pairs.py) covers the Cartesian product of all 45
  allowlisted unit identities, including the diagonal. Both dtypes
  use a fixed 3 × 4 matrix with the lower and upper accepted magnitudes,
  both zero signs and ordinary values, under `np.errstate(all="raise")`.
  Each call receives rows in unit order A, B, A. Constructor, final-axis
  stack and final-axis concatenate give 12,150 comparisons. There were
  1,575 native returns, 90 delegated returns, 10,368 matching
  `UnitConversionError` and 117 matching `FloatingPointError` exceptions,
  all exceptions delegated. [The records](raw/pairs.json) enumerate
  every case. This exhausts the selected matrix only.
* [Upstream tests](upstream.py) compare ten unmodified Astropy
  `test_quantity*.py` files in separate processes. Every test identifier
  and status matched, including skip attributes. Per mode 1,883 passed,
  19 skipped and two had expected failures. Both runs reported the
  same unregistered `slow` marker warning. The [plain](raw/plain.log)
  and [scoped](raw/scoped.log) logs include source hashes. The scope
  accepted 19 and declined five operations and restored both bindings.
  Most tests exercise ordinary Astropy. Initial [plain](raw/plain-setup.log)
  and [scoped](raw/scoped-setup.log) setup excluded Astropy's own
  `conftest.py`, leaving one missing fixture in both modes. Including the
  upstream configuration ran the thread-safety test without editing it.
* [Verifier tests](test_verify.py) passed all 30 cases, including damaged
  array bytes, role schedules, dropped failures, altered skip reasons,
  changed state evidence and threshold boundaries. [The package rebuild](raw/rebuild.json)
  matched all 51 package payloads from the retained wheel. ZIP wrapper
  bytes across separate builds are outside this comparison.

## Unresolved failure in time-series admission

[The complete run](raw/full.log) passed 10,965 tests and 389 additional
subtests. The single failure was
`test_read_only_guard_restores_complete_nonzero_metadata_and_actual_errno[pipeline]`.
[An isolated run](raw/ambient.log) passed 18 and failed the same assertion
in mode `default`. These calls use the [time-series guard](../../../src/rastropy/_timeseries_scope.py)
with the Quantity scope inactive. In the [strict test](../../../tests/test_guard_ambient.py)
the first reported difference was byte 22, zero after the call and 0x10
before it. After the ten-byte key prefix this is offset 12 of the glibc
x86-64 environment, in the x87 instruction history. The traceback alone
does not reveal every differing byte.

[Guard witness](guard_witness.py) recorded 1,920 before/after pairs per
wheel, spanning three owner modes, 128 rounds and five controls. Immediate
guard comparisons differed in 5 of 384 on the [previous wheel](raw/guard-catalog218.json)
and 9 of 384 on [this wheel](raw/guard-quantities219.json).
Adjacent captures and explicit restores had zero differences on either.
Each sleep control changed on all 384 pairs and also involved byte 38
in the MXCSR field. Counts include zero history seeds and switched and
unswitched trials. These witnesses do not reproduce every precondition
of the strict test. They cannot assign a cause to either failure.

A [standalone C experiment](fenv_control.c) using no Python packages
observed changes in 426 of 1,024 integer-loop trials, at offsets 12–16,
18 and 19. Adjacent comparisons, immediate restores and loop followed
by restore all had zero changes across 1,024 trials each. See the
[raw images](raw/environment.csv) and [prior observations](../development216/STATE.md).
Independent variation on this machine is established. The cause in the
specific Python failures and a full-state guarantee remain unresolved.
No bytes were masked, no test was relaxed and the failed test receipts
remain part of the audit.

## Reproduction

After the [wheel setup](REPORT.md#verify-and-reproduce) with the same
`PYTHONPATH` and thread limits, use a clean output directory for new records.

```sh
uv run --locked --offline --no-sync python -B "$o/differential.py"
taskset -c 1 uv run --locked --offline --no-sync python -B "$o/pairs.py"
taskset -c 1 uv run --locked --offline --no-sync python -B "$o/upstream.py" plain
taskset -c 2 uv run --locked --offline --no-sync python -B "$o/upstream.py" scoped
taskset -c 0 uv run --locked --offline --no-sync python -B -m pytest -q tests/test_guard_ambient.py
taskset -c 0 uv run --locked --offline --no-sync python -B "$o/guard_witness.py" --output "$d/guard-new.json"
cc -O2 -std=gnu11 -Wall -Wextra -Werror "$o/fenv_control.c" -lm -o "$d/fenv_control"
taskset -c 0 "$d/fenv_control" > "$d/environment-new.csv"
```

[The full launcher](full.sh) additionally uses a locked Lightkurve
installation, a local Kepler FITS file and CPU 2. Its recorded absolute
paths are specific to this host. The x87 diagnostic is GNU x86-64 specific
and the observed counts can vary with scheduling.
