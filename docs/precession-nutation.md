# Experimental precession/nutation reuse

`rastropy.reuse_precession_nutation()` is an explicit context for repeated
original Astropy/Astroplan transformations on equal TT grids. Original ERFA
computes a miss; a hit returns a fresh owned, writable C-order matrix array.
The cache contains no alternative precession/nutation approximation.

```python
from rastropy import reuse_ephemerides, reuse_precession_nutation

with reuse_ephemerides(), reuse_precession_nutation():
    # Existing original Observer/Time/SkyCoord calls stay here.
    result = observer.altaz(times, targets[0])
    other = observer.altaz(times, targets[1])
```

The scopes own different ERFA slots and use independent locks, ContextVars,
counters and budgets. Their budgets are additive. Construction changes no
function binding. Entry and exit require the main thread and owning Context;
nested/reused owners are rejected. Ordinary body errors trigger cleanup.
Only `erfa.pnm06a` is temporarily wrapped. The core function and pre-bound
aliases remain original; aliases bypass reuse. Binding/function reflection can
observe the wrapper.

Admission uses the observed Linux CPython 3.12/Astropy 7.2.4/NumPy 2.5.5/
PyERFA 2.0.1.5 release context, exact original source and callable/helper
bindings, default NumPy error policy, nearest rounding and no active supported
profiling/monitoring. Inputs must be equal-shaped plain aligned contiguous
native-float64 one-dimensional arrays, lengths 3, 100 or 256–131072. JD1 must
be integral in `[2415021, 2488069]`; JD2 must be signed zero or finite normal
with `abs(JD2) <= 0.5`. Unsupported calls use original ERFA. Unsupported/older
native builds enter passively. Enabling a backend after passive entry needs a
new scope.

The default retained-buffer budget is 64 MiB and sixteen entries. `max_bytes`
accepts plain integers from 32768 through 128 MiB; `max_entries` accepts 1–32.
Budgets account actual retained native buffer capacities, not whole-process
memory, allocator bookkeeping or transient caller/output arrays. Scope exit
clears entries and payloads; a small reserved entry-vector capacity can remain
in the inactive scope object. `scope.snapshot()` exposes counters, lifecycle
state and accounted storage. Counters do not measure workflow coverage.

## Numerical and selected-state contract

Complete ordered date words resolve hash collisions and distinguish signed
zero and different JD partitions. Source reasoning treats original ERFA as a
deterministic computation under fixed inputs, runtime, floating environment and
errno, with successful allocation and no asynchronous/global mutation. The
matrix is fully initialized by original PNM06A; no partially initialized
ASTROM structure is memoized.

A state-blind initial implementation produced identical matrices but failed a
sticky floating-point observation: after equal cleared flags, original ERFA
set `FE_INEXACT` while a cached hit left it clear. That source, binary and
counterexample are retained; matrix equality alone was not promoted to full
parity.

The corrected native stores a genuine opaque input environment and actual
libc errno with each date key, then learns the genuine output environment. It
supports the recorded Linux x86_64 glibc ABI; other builds enter passively. The
opaque state has no Python constructor or raw-byte restore interface, and
opaque state objects and stateful cache access are bound to one owning thread.
Raw probe/store operations retain their previous thread behavior. The complete saved
image participates in key matching. Guard, output-copy and bookkeeping work
finishes before replaying the learned outgoing image.

The focused suite passed 290 Python cases and 321 subtests; all 79 Rust tests
and strict Clippy passed. Direct C/native checks from zero and genuinely seeded
nonzero x87 metadata reproduced all 36 environment/errno bytes. These are finite
empirical checks, not uniform platform or trap proofs.

A stricter whole-recipe full-image check failed on a cold call: matrices and
control/flag/errno observations matched, but x87 instruction/data metadata did
not. The original failure and all payloads remain retained. A separate C-only
sleep control changed the same metadata without invoking ERFA or the cache,
and matched genuine ERFA A/A pairs also differed. Thus this host can change
these observations independently of caching; its precise kernel/hypervisor
cause remains unproved. No bytes were normalized and no assembly repair was
introduced. Full-image equivalence remains unresolved.

The captured environment is not all process state. Arbitrary GC/finalizer or
signal timing, concurrent/global mutation, trap/stack/register behavior outside
the admitted ABI, allocation failures/identity, warning-registry internals,
traceback identity and complete hidden state remain separate proof obligations.
Finite tests cannot establish uniform equivalence over every representable
date/environment or platform. The 100×/90% goal remains unmet.

## Actual call reach

An original-only execution retained all 84 units, four plot regions and sixteen
rendered files of the selected official Astroplan recipe, with its two recorded
historical name corrections. It observed 433 eligible PNM calls on 204 exact
vector keys: 202 repeats at length 3, fifteen at length 100 and twelve at length
4,320. Scalar calls remain reference calls. These are TT inputs; older EPV/TDB
logs do not establish their identity.

A separately declared complete collection retained all 542 per-call typed
input and paired matrix records through those 84 units, four plot regions and
sixteen rendered files. All matrix bits, input bits/layouts, warning observations,
and the recorded x87 control/status/tag image, MXCSR and actual errno matched.
Thirty instruction/data/opcode metadata discrepancies remain visible in the
unaltered full state images. This collection allowed only metadata differences
to continue; any numeric or other declared observation mismatch would stop it.
It does not replace the earlier failed full-image gate. The independent reader
also retains eighteen hit post-image differences from the earlier learned image
and thirteen genuine post-image variations on repeated exact before keys. Thus
no deterministic complete-image transition is claimed.

Actual state-aware reuse made 198 hits and 235 stores/misses, with 109 scalar
fallbacks and 219 evictions. The earlier date-only 229-repeat opportunity count
cannot be transferred to the corrected scope. See the source-bound
[development evidence](benchmarks/development198/REPORT.md) for independent
payload audits, exact source/native identity, resource limits and retained
failures.

This is a selected component contract reached by original classes, not a
complete-recipe state or speed qualification. No project/population vote follows
from call counts, exact matrices, scope counters or a successful correctness
run. A qualified speed result requires its own fixed experiment and stability
screen.
