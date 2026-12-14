# Development205: cold state repair and allocation controls

Main now preserves the captured FENV and actual errno across the extra input
bootstrap in default-mean preparation. The guard ends **before** detached
classification and floating summation. Exact, unsupported and structural-error
first calls retain their selected state; deliberately inexact sums retain their
real arithmetic flags. This is a bounded correctness repair, not full-state or
performance qualification. **The 100×/90% goal remains unmet; 0/10 selected
projects qualify.** The ten-project engineering corpus is not a population
estimate of astronomers' workflows.

## Current implementation and tests

The only production changes are the private
[bootstrap guard](../../../rust/src/default_mean/bootstrap_ambient.rs), its
entry/finish points in [default_mean.rs](../../../rust/src/default_mean.rs), and
[16 fresh-process regressions](../../../tests/test_default_mean_cold_state.py).
No allocation hint or spatial-median binding was integrated.

| Revision | Native SHA256 | Role |
| --- | --- | --- |
| Previous Main | `88bc6b44c9f444bcdc8a33e30f704fb9ce099abb333c0ef92940b974343187a0` | Retained baseline |
| Isolated hint | `f1d8d89e6a8c5b4be46a4fff99e9092e06eead587e20fc2c2ecdcd435b40f53b` | Explicit experimental bool, no public wiring |
| Isolated prefix repair | `f88bb390ed441193ce16186a923fb2545d5fc15922342116afe574b388ccb179` | Intervention controls |
| Current Main | `96703fb2d5b7c6090db2e698e595550699109f3b915ca4858b58d744773f4062` | uv locked release build, 2,194,968 bytes |

Current Main passed **124 Rust tests and strict release Clippy**. The selected
core cohort retained **750 passes and one failure**. All 16 new cold-process
regressions passed, covering native/big-endian f32/f64 crossed with exact sums,
late infinity/`None`, wrong-layout/`ValueError`, and genuine inexact arithmetic.
They assert the incoming flags/errno, output bytes and unchanged inputs; exact
and declining cases also compare the complete captured image.

The failing case is
`test_guard_ambient.py::test_read_only_guard_restores_complete_nonzero_metadata_and_actual_errno[legacy]`:
the after-image differs at key byte22, in x87 instruction-pointer metadata.
The failure is retained, without retry, normalization or waiver. Earlier strict
state failures remain in the historical reports. The new repair does not
establish complete import/factory/guard/entry/exit state equivalence.

## First-use localization and intervention

Fresh legacy, hint-False and hint-True controls all add `FE_INEXACT` on their
first late-infinity call, despite returning `None` before summation or output
construction. Reversing dtype order reproduces the first-call effect with f64.
GC was collected and disabled in these staged controls. These observations
exclude a requirement for sums/output construction; they do not identify one
unique initializer. Source review finds lazy rust-numpy CAPI/version/borrow
initialization and PyO3 GIL transitions in the compensated prefix.

The isolated prefix repair retains exact before/after images on 16 saved
exact/declining observations. Eight additional valid-first controls preserve
flags4/errno33; eight deliberately inexact controls retain flags4→36/errno33.
The independently decoded baseline/intervention corpus contains **40 rows,
80 complete images, 72 typed numeric payloads and four `None` outcomes**. A
separate 16-child regression corpus also passed before integration.

This is finite intervention evidence. The GNU/Linux x86-64 guard assumes the
qualified 32-byte glibc `fenv_t`, successful genuine libc capture/restoration,
ordinary genuine import/dtype/borrow bindings, and no effectful foreign hooks
or asynchronous mutation during compensation. Unsupported targets/capture
failure are no-ops. PyO3 argument marshalling, output construction and final
return/error handoff remain outside the guard. It never restores entry state
over scientific arithmetic. See the copied
[design and assumptions](sources/bootstrap-prefix-prototype/README.md).

## Memory controls: different work boundaries

Six unchanged fixtures cover 100,000, 1,000,000 and 10,000,000 rows, with clean
native f64 and masked native f32. These controls use baseline native **88bc**;
they do not time current Main9670 or the isolated prefix repair. Each case retains 42 outputs, including
preflights, warmups and 12 balanced rounds. Independent readback checked **252
outputs, 216 timed calls and 1,623 typed array references**.

The native role includes owned data/mask/starts snapshots, classification,
summation and transient freeing. The fresh-copy control copies data only and
frees its output after capture. The reused-copy control preallocates/prefills
its data-only destination before the schedule and retains it throughout.
Their lifetimes, arithmetic and persistent memory differ. They are not
equivalent workloads, removable-time estimates or borrowed-input proofs.

For 10m clean f64, median process CPU times were 134.484 ms for native prep,
110.423 ms for the fresh data-only copy and 7.562 ms for reused data-only copy.
Their median minor faults were 19,532, 7,779 and zero respectively. Allocation
costs merit investigation; these unequal controls supply no speed ratio.
The complete [compact observations](results/memory-summary.json) retain all
six cases and the declared clock/counter boundaries.

## Isolated allocation-hint experiment

The probe advises only whole base pages inside the requested extent of a fresh
owned integer snapshot, before filling it. GNU/Linux `MADV_HUGEPAGE` failure is
ignored while restoring actual TLS errno; other platforms are no-ops. It does
not advise caller memory or change a global setting. The pure checked range
tests, existing suite and strict Clippy passed: **128 Rust tests** in this
isolated crate. Actual page backing and exact fresh-Vec extents are not proven
by a syscall trace.

The host's fresh policy observation records NumPy2.5.5's default allocator,
enabled NumPy hugepage advice and Linux's selected `madvise` policy. NumPy's
[global configuration](https://numpy.org/doc/stable/reference/global_state.html)
and [versioned allocator source](https://github.com/numpy/numpy/blob/v2.5.5/numpy/_core/src/multiarray/alloc.c)
motivate this experiment; they do not establish what backed past allocations.

Two initial runtime attempts failed on an assumed cold flag neutrality,
before any hint-enabled call. Both failures remain retained. The replacement
witness stores every row before checking it and keeps the cold gap explicit.
Normal and forced-EPERM runs each retained **171 native observations**:
three sequential cold observations, 84 warmups and 84 warm selected checks.
Output bytes, inputs, seven strict bool failures without truth/repr callbacks,
errno and selected warm flags passed. The trace contains **49 hint-call
advice events**, including **12 warm valid True calls returning injected
EPERM**, with aligned ranges disjoint from captured input buffers.

The genuine NumPy preparation supplies the numeric oracle; its recorded state
is diagnostic because it executes a different sequence of ufuncs. NumPy has
[explicit float-status clearing paths](https://github.com/numpy/numpy/blob/v2.5.5/numpy/_core/src/umath/ufunc_object.c).
The corrected witness compares omitted/False/True at the same native boundary
and checks fixture-specific exact/inexact arithmetic expectations. Full opaque
state equality, cold equivalence and advice backing remain unqualified.

## Fresh-process 10m characterization

One binary, four complete fixtures, and three fresh processes per fixture were
prepared in a seeded fixed order. All 12 roles load isolated hint binary **f1d8**,
not current Main9670 or prefix f88. A1/A2 pass False and R passes True; **these
are native option roles, not Astropy/candidate roles**. False means no new
helper advice, not absence of inherited NumPy/VMA advice. Each process retains
one preflight, one warmup and 12 timed calls. All **168 outputs and 1,230 typed
references** passed readback, including across-role input/oracle equality.

Median process CPU milliseconds and median process minor faults are:

| Complete 10m fixture | A1 ms | A2 ms | R ms | A1/A2 faults | R faults |
| --- | ---: | ---: | ---: | ---: | ---: |
| f64 native clean | 124.850 | 121.759 | 49.548 | 19,532 / 19,532 | 625 |
| f64 big-endian NaNs | 127.419 | 116.159 | 73.921 | 19,532 / 19,532 | 3,435.5 |
| f32 native masked | 64.327 | 81.673 | 31.701 | 9,766 / 9,766 | 568 |
| f32 big-endian masked | 67.195 | 64.580 | 41.289 | 9,766 / 9,766 | 568 |

Raw wall/process/thread endpoints, counter observations and all samples remain
retained. Counter windows extend beyond the workload clocks; process and
current-thread scopes differ, and thread ticks are quantized. Processes are
not paired samples or identical physical-page histories. There is no ratio,
bootstrap, A/A qualification, Astropy timed role or whole-workflow claim here.
See [compact medians](results/Root-compact-summary.json) and
[matrix readback](results/matrix-readback.json).

## Actual CCDProc arguments and adjacent Rust prototype

A bounded original-only replay completed all 31 reduction-toolbox units and
captured both genuine normalized SciPy rank-filter calls. Sixteen retained
inner array references passed readback. Both inputs are complete 100×232 native
f64 arrays containing 23,200 normal words, with identical payloads. The second
input is a distinct view sharing storage; outputs are distinct/nonsharing.
This repeats one observed image, not two independent datasets.

The separate safe Rust prototype implements exact 11×11 reflect rank60 using
a rolling sorted121-value multiset and a fresh121-value selection control.
Both reject zeros, nonfinite and subnormal words before any output sink call.
Nine pure Rust oracle tests passed, including all 1..12 image dimensions,
256 four-value 2×2 tie patterns, row turns and rejection/resource boundaries.
The actual baseline is SciPy's compiled rank selection, not a Python loop or
an invented whole-image neighborhood materialization.

A separately built raw-word harness computed both algorithms on both complete
captured arguments. Independent readback compared **92,800 output words** with
the corresponding genuine SciPy NPY payloads and all four full write-count
files. The numerical gate passed. There is **no Python binding, public scope,
FP/errno-state comparison or performance measurement** for this prototype.
It is adjacent CCDProc/SciPy work, not a new Astropy API or a completed CCDProc
project. See [numeric readback](results/ccdproc-median-observed-readback205.json).

## Proof status and next work

| Obligation | Status |
| --- | --- |
| Original addition tree, integer word classification and reflect/multiset rank argument | Conditional source arguments; not machine-checked equivalence proofs |
| Retained output, input and selected failure/state observations above | Empirically validated on exact declared source/binary/input revisions |
| Prefix cold-state intervention | Validated finite controls; no unique-cause or all-runtime theorem |
| Full opaque guard/entry/exit state | Unresolved; strict current failure retained |
| OOM/private allocations, replaced runtime hooks, async/concurrent observations, other ABIs | Explicit assumptions/gaps, not established parity |
| Spatial-median Python integration and complete selected workflows | Unfinished |
| 100× on 90% of astronomers' workflows | Unmet; no new qualified project or population inference |

The next preparation experiment is the source-only
[borrowed-input design](sources/borrowed-mean-design/DESIGN.md): integer
preflight followed by the unchanged mapped addition tree while holding genuine
readonly leases and the GIL. GIL ownership alone does not exclude foreign
native writes. Longer mutation-exclusion/scheduling intervals, output allocation
and the existing N-byte public mask guard need separate validation. Nothing
from that design has been implemented or measured.

## Reproduction and evidence limits

Main was built with `uv sync --offline --locked --extra benchmark-data
--config-settings-package 'rastropy:maturin.build-args=--profile release --locked'`.
Current tests use `uv run --offline --locked --no-sync`, pinned runtime/source
and the selected cohort recorded in the raw plans. A focused current command is:

```sh
uv run --offline --locked --no-sync pytest -q tests/test_default_mean_cold_state.py
uv run --offline --locked --no-sync cargo test --release --locked --offline -- --test-threads=1
uv run --offline --locked --no-sync cargo clippy --release --all-targets --locked --offline -- -D warnings
```

All scientific runs were Root-owned and serialized on CPU1, with numeric/build
thread counts 1 and empty PYTHONPATH. Bench/science lanes used 384MiB owned RSS,
512MiB reserve and300 seconds; Rust/build lanes used 768MiB with the same reserve
and deadline. The top-level [terminal index](results/closed-phases205.json)
contains 47 phases, three retained nonzero exits, no resource violation and
empty owned trees. The two separately closed CCD argument-capture phases are
bound by their original terminal/readback evidence.

This folder publishes reviewable source copies and compact observations.
`PUBLISHED-SOURCES.json` maps exact original and copied bytes; source files with
`.txt` suffixes are review copies. Full NPY blobs, executables, runtime bodies,
plans and process receipts remain in `benchmark-results/development205` and
the pinned `/tmp/rastropy-next205`/capture paths. This is **not a standalone
runtime or raw-data bundle**. The folder verifier checks its frozen bytes only;
it neither rebuilds nor proves scientific/runtime execution. Development204's
sealed folder remains unchanged.
