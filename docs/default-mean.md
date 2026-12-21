# Guarded default-mean preparation

The current experimental `accelerate_binning_pipeline(mean=True)` scope can
replace the preparation stages of Astropy 7.2.4's default `nanmean_reduceat` with
Rust. It retains that original function's identity and code, genuine
`get_data_and_mask`, and NumPy maximum/division, missing-group NaN assignment
and original masked-class reconstruction. The owned `reduceat` binding selects
the original default callback by identity and dispatches the admitted preparation
there; the full Original reducer body is not executed on a native acceptance.
Lightkurve's RMSE and nanstd callbacks remain genuine Original operations.
Direct saved mean/reduceat function calls remain Original; aggregate aliases
resolve the owned module helper dynamically.

```python
import lightkurve as lk
from rastropy import accelerate_binning_pipeline

curve = lk.read("unchanged-original-kepler.fits")
held_bin = curve.bin
with accelerate_binning_pipeline(mean=True) as scope:
    binned = held_bin()
print(scope.snapshot()["reduction_counts_delta"])
```

`mean=False` selects gap/index work without creating a new enabled default-mean
owner. It is a current API option, not a replay of development202's frozen
binary. The public argument-free `accelerate_downsampling()` remains the legacy
explicit nanmean/nanmedian scope; its domain and 64-group threshold do not imply
new default-mean acceleration. The `rastropy.timeseries` facade's automatic
default path likewise retains its existing gap/index behavior. The new route is
the explicit pipeline context, including aliases already held inside unchanged
Lightkurve. Imports install no patches.

## Supported preparation

| Property | Current guarded domain |
| --- | --- |
| Runtime | Qualified CPython 3.12.16/Astropy 7.2.4/NumPy 2.5.5/PyERFA 2.0.1.5 on GNU/Linux x86-64; actual source/native bindings and ordinary numeric controls |
| Float payload | Exact rank1 aligned C-contiguous ndarray, float32 or float64; native/little/big byte orders; no dtype metadata/fields |
| Masked input | Exact genuine library MaskedNDArray with sealed MRO/properties, plain canonical 0/1 bool mask of matching shape, and no getter/data-class overrides |
| Partition | Exact native-intp aligned C-contiguous starts; strictly increasing from0; final stop is the payload length; 1 through 1,000,000 groups |
| Limits | 10,000,000 rows and 128 MiB of checked requested additional native buffers; no independent per-segment cap |
| Numeric words | Finite signed zeros, arbitrary quiet-NaN signs/payloads, and admitted finite normal magnitudes: [1e-30,1e30] for f32 or [1e-100,1e100] for f64 |
| Literal routes | Integer Columns, unknown subclasses/callbacks, invalid/empty partitions and other unsupported inputs retain Original behavior |

Infinity, signaling NaNs, nonzero subnormals and unsupported magnitudes decline,
including concealed raw values underneath true masks. Valid initialized allocation extents and stable caller data are assumptions;
exact ndarray type alone cannot reject unsafe pointer fabrication. Input snapshots are owned
before detached Rust work. Bool bytes are not interpreted through an unchecked
Rust bool reference. Opposite-endian words are decoded by integer operations,
without widening their floating-point arithmetic.

The 128 MiB limit counts requested raw input/mask snapshots, starts, sums and
counts, not allocator capacity, Python objects, caller arrays or original
intermediate arrays. It is distinct from the 384 MiB process limit used by the
fixed benchmark policy. Python mask validation also creates bounded temporary
byte buffers. Nominal10m/1m maxima do not guarantee a whole workflow fits.

## Conditional source argument

NumPy's add.reduceat copies a group's first element, then adds the input-dtype
pairwise sum of the remaining tail. A singleton is copied without addition.
The eight-lane/block128 tree and the final first-plus-tail addition matter;
`+0 + pairwise(full_group)` from explicit nanmean is a different algorithm.
The native kernel preserves row positions, maps missing words to positive zero
without compaction, and counts nonmissing elements. [Pinned NumPy source](https://github.com/numpy/numpy/blob/v2.5.5/numpy/_core/src/umath/ufunc_object.c),
[add loop](https://github.com/numpy/numpy/blob/v2.5.5/numpy/_core/src/umath/loops_arithm_fp.dispatch.c.src),
[pairwise tree](https://github.com/numpy/numpy/blob/v2.5.5/numpy/_core/src/umath/loops_utils.h.src).

The global union of NaNs and supplied masks reproduces `mask.any()`: no missing
value means `out_mask=None`; missing values anywhere produce per-group empty
mask information. An all-false supplied mask is not the same input state as no
mask. Counts and sums feed the original finishing expressions. In particular,
float32 sums divided by intp counts produce the original float64 intermediate;
there is no explicit-nanmean cast back to float32. All-missing groups use the
original NaN assignment and class reconstruction, without an empty-slice
warning replay. The source is [Astropy's specialized default](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/downsample.py).

An induction over that tree is conditional on equal IEEE rounding, dispatched
operations, compiler behavior and stable ordinary hardware controls. Bounds and
grid arguments exclude supported normal-addition overflow/subnormal paths;
they are not an independently checked theorem about the installed wheel.
Defensive post-sum rejection outside those premises is not state-neutral by
construction. Exact-order reasoning is separate from finite executed tests.

## Callback and lifetime assumptions

Before extraction, concrete getter/factory code, relevant Masked registry/MRO,
selected NumPy add/isnan/diff implementation/dependency bindings and dtype bindings are checked.
The ordinary `info` attribute is allowed without being read or copied: the
source-sealed unmasked getter creates an exact ndarray view, and the original
reconstruction does not transfer input info. Unknown getters/array hooks reject
before candidate extraction. A later native numeric decline may create an extra
ordinary view before Original reextracts; it repeats no admitted user callback,
but private allocation/refcount equivalence is unproved.

A fresh pipeline enters its actual reducer owner before owning aggregate code.
An existing genuine outer reducer owner is reused without changing its flags.
The code guard admits only the exact active source-authenticated pipeline,
canonical base code, its actual installed code, owning Context/thread and exact
attached reducer owner. It does not permit arbitrary aggregate-code drift.
Exit cleans actual owned bindings, records drift and preserves body-exception
precedence. Reused outer owners remain responsible for their own exit.

Snapshots separate original gap/index activity, legacy explicit reductions and
`default_mean_counts`; top-level `reduction_counts_delta` records actual attempts,
acceptances, rows and groups. Installation alone is not native acceptance. A
private capability or a matching function name does not establish execution.

## Declining a late invalid value

The current source protects binding, snapshotting **and the entire integer
scan**. Earlier builds through `c4cadf2` restored the floating-point
environment and `errno` before the scan. A decline on the final word could
therefore return with state changes acquired during that scan.

The [Python 3.11 run](https://github.com/BowangLan/rastropy/actions/runs/50757338456/job/156628019808)
at `f3d2771` had 21,535 passes and one failure in the portable suite.
The [unaltered log excerpts](benchmarks/mean_preflight/ci-311.txt)
show a strict mismatch for the private helper on a big-endian float64 array
ending in infinity. In the saved 46 bytes, 11 bytes changed to zero, all at
offsets 22–34. After the ten-byte header these are x87 instruction and data
history in [glibc's layout](https://codebrowser.dev/glibc/glibc/sysdeps/x86/fpu/bits/fenv.h.html).
The control and status words, MXCSR and actual `errno` matched. The earlier
[standalone C experiment](benchmarks/development263/CHECKS.md#floating-point-environment)
observed changes in these fields without a reducer. We cannot locate the
event within this particular call. The private test also runs on Python
versions outside the public scope's admitted runtime.

The [implementation](../rust/src/default_mean.rs) moves the captured state
into a one-use closure. The following argument assumes successful capture
and restoration on the calling thread, the pinned PyO3 implementation,
ordinary glibc and NumPy bindings, and no interfering callbacks or signals.

* A binding failure drops the guard before returning to Python.
* [PyO3 0.27.2](https://github.com/PyO3/pyo3/blob/v0.27.2/src/marker.rs#L594-L605)
  calls the detached function synchronously. An invalid partition, mask or
  word, or a failed integer buffer reservation, drops the uncalled closure
  and restores the saved state before reattachment.
* Once all inputs pass, the closure restores and disarms the guard before
  the first sum. Inexact arithmetic can set flags. Even a subsequent
  rejection of a computed sum cannot restore the earlier image over them.
* The guard has gone out of scope before PyO3 can
  [release deferred references](https://github.com/PyO3/pyo3/blob/v0.27.2/src/internal/state.rs#L252-L265).
  Reattachment, finalizers, output construction and observation from Python
  remain outside the argument.

The [Rust tests](../rust/src/default_mean/tests.rs) check the point at which
the closure runs for both byte orders and precisions, including an infinity
under a true mask. A [GNU x86-64 control](../rust/src/default_mean/bootstrap_ambient.rs)
deliberately changes exception flags and `errno` on each side of the
boundary. The [fresh-process](../tests/test_default_mean_cold_state.py) and
[late-decline](../tests/test_default_mean_decline_state.py) tests still
compare every stored byte. Run them on a newly built extension with

```sh
cargo test --release --locked --lib default_mean
uv run --locked python -m pytest -q tests/test_default_mean_cold_state.py \
  tests/test_default_mean_decline_state.py tests/test_guard_ambient.py
```

Local release builds on Linux x86-64 passed all 462 Rust tests and all
224 cases in `test_default_mean*.py` and `test_guard_ambient.py` under
CPython 3.12.16. With `--portable`, CPython 3.11.18 and 3.13.18 each
passed 124 of these checks, including every cold-start case. The other
100 tests require the 3.12 profile and were skipped. These checks
leave full state equivalence open. The following reports describe
the historical builds and retain their original results.

## Development203 evidence and unresolved state parity

The frozen development203 release native image has SHA256
`21f4f06fad1607686e6bfa7c6edb21e138f39488c2111e43e4b26107b35182d8`.
The initial private/native Python cohort passed178 cases, the release Rust cohort
passed118 tests, and strict release Clippy passed. The final selected optional
Lightkurve profile passed301 tests. These are source-tree checks, separate from
wheel, full-suite and release acceptance.

The broader development203 core cohort **failed**:650 passed and one strict guard-state
case failed at byte22 of the complete46-byte captured FENV/actual-errno image.
Earlier source revisions also retain their failed state and callback tests.
The24 warmed, confirmed-native reducer state comparisons passed in selected
cohorts, including the current profile. They cover a helper-call window inside
an entered owner; constructor/entry/exit are outside the armed window. They do
not supersede the broader failure or establish universal equivalence.

A fixed2048-observation control experiment retained all images, without masking,
normalization, retry or exclusions:

| Operation | Calls | Complete-image differences |
| --- | ---: | ---: |
| Python no-op |512|0|
| Integer-only Python loop |512|29|
| Native state capture |512|1|
| Current read-only guard |512|2|

All32 differences in that experiment were confined to x87 instruction/opcode/data
metadata; rounding, exception flags and actual errno matched. Guest context-switch
counters were zero for changed intervals. Those counters do not rule out other
asynchronous effects, and neither the cause nor guard neutrality is proven.
The raw control report is SHA256
`3670e367f9ac451c01a9b93bf3f0be235028ce01dc979c92b638c599bfc6ed11`.
The strict tests remain unchanged and failing observations are retained.

The guard's substantial read-only checks execute inside a capture/restore
`finally` span. Its synchronous argument requires no asynchronous state changes
or callbacks, stable trusted bindings, and successful capture/restore on the
qualified ABI. Bootstrap, return and observation windows remain gaps. Restoring
metadata after the genuine arithmetic tail would also overwrite state changes
observed in Original controls; no such compensation is applied.

Complete observed Lightkurve output gates and fixed timing matrices are run only
as **diagnostics** while this full-state gate is unresolved. They require actual
native reach and independently retained output bytes; passing those checks does
not qualify full-state equivalence, speed, population coverage or a release.
The selected ten-project denominator remains unchanged at0/10 qualified.
See the [development203 report](benchmarks/development203/REPORT.md).

## Typed-buffer revision in development204

The development204 typed-buffer revision copies the input bytes directly into
aligned owned integer words, normalizes byte order once, then classifies and
maps every word before creating a read-only float view. Each segment writes one
count. The value allocation is freed as its original integer type; the view
neither owns nor copies it. Missing positions and the floating addition tree are
unchanged. There is one N-value native snapshot. The resource formula is
`N*width + (mask ? N : 0) + G*(2*sizeof(intp) + width)`; requested buffer bytes do
not bound allocator capacity or process RSS.

This supplies a conditional source argument for the same operands and addition
dependencies. It assumes valid initialized input allocations, no out-of-band
mutation, the declared integer/float layouts and ordinary qualified compiler and
IEEE behavior. It does not prove generated instruction ordering, full floating
state, allocation failures, asynchronous behavior or private allocation identity.

The typed release binary SHA256 is
`29453d3c41175be0cfe8848eb6483e2acb75bedf5714c0ce766684083c46e48d`.
Its focused native/Python cohort passed 262 checks, the Rust cohort passed 121,
strict Clippy passed, and the isolated Lightkurve dependency profile passed 385.
These include 84 new state cases: supported early segments demonstrably raise
inexact, while a later unsupported raw word or noncanonical mask declines before
arithmetic and preserves every byte of the captured state in the selected calls.
Both endian orders and masked hidden invalid values are covered.

The broader affected run retained **734 passes and one failure**. Its failure
occurred at the required nonzero incoming x87-metadata seed, before the selected
guard comparison. This does not erase the development203 after-state failures
or establish state neutrality. Two complete observed Kepler read/bin recipes
passed fresh reference/reference/candidate output checks, including all 25 input
and 27 output columns; 924 array references were independently checked. These
finite observations remain diagnostics with zero whole-project votes.

Four instrumented phase studies and external hardware sampling locate remaining
mapping costs; they cannot qualify speed. The fixed private OLD/NEW native-only
comparison used distinct compiled libraries and a genuine NumPy preparation
oracle. All 12 cases retained 504 outputs, 3,582 typed array references and 432
timed samples. Every A/A stability screen failed. The descriptive OLD/NEW ratios
of 1.208–1.660× therefore do not support a speed claim, and neither library role
is an Astropy timing baseline. The
[development204 report](benchmarks/development204/REPORT.md) retains these results.

## Executed integer AVX2 mapping in development204

The development204 release-mode native binary has SHA256
`88bc6b44c9f444bcdc8a33e30f704fb9ce099abb333c0ef92940b974343187a0`.
It adds integer AVX2 classification, missing-value mapping and counts to the
typed-buffer revision. Runtime CPU/OS feature detection selects that path;
other CPUs and architectures retain the scalar implementation. Owned snapshots,
the complete classification phase before floating arithmetic, resource limits
and the copied-first/pairwise-tail addition tree remain unchanged. This is a
source-level argument under the preceding allocation, mutation and numeric
assumptions, not a proof of every generated instruction or runtime state.

The actual validation host reported AVX2 support. Direct Rust comparisons
covered all eight format/byte-order/mask specializations against scalar mapping.
The focused Python cohort passed 262 checks, the Rust cohort passed 124 tests,
strict Clippy passed, and the broader core cohort passed 735 checks. These are
source-tree validation results, separate from installed-wheel, full-suite and
release acceptance.

The optional dependency profile **failed** with 384 passes and one strict
read-only pipeline-guard after-state mismatch. The first reported difference was
byte22 of the captured image, in x87 instruction metadata. This is an after-state
failure, distinct from the typed revision's incoming-seed failure. Both remain
retained alongside development203's after-state failures; the passing core and
focused cohorts do not establish full-state equivalence.

Fresh A1/A2/R gates for both complete original Kepler read/bin recipes passed
their retained-output comparisons. Independent readback checked 924 typed array
references, preserving all 25 input and 27 output columns. These finite numeric
and selected-observable checks remain diagnostics while state parity is
unresolved. The separate typed/SIMD timing matrix completed all 12 cases with 504 matching
outputs and 3,582 independently checked typed references. All A/A screens failed;
its 1.005–1.611× ratios remain descriptive. There is no qualified speed,
whole-project, release or population claim, and the fixed denominator remains
0/10 qualified projects. The overall 100×/90% target remains unmet. See the
[development204 report](benchmarks/development204/REPORT.md) for source identities,
executed evidence and retained failures.

## Cold input-bootstrap repair in development205

Current Main native SHA256 is
`96703fb2d5b7c6090db2e698e595550699109f3b915ca4858b58d744773f4062`.
A private stack guard preserves complete captured FENV and actual errno across
extra exact-array/CAPI/dtype/borrow/snapshot initialization. It is consumed
before the main detach, integer map and floating addition tree. Prefix errors
restore on drop. Real arithmetic and output construction are outside the guard.
The qualified GNU x86-64 ABI, genuine ordinary runtime bindings and no effectful
foreign hooks/asynchronous mutation are explicit assumptions; unsupported
platforms/capture failure are no-ops. This is not arbitrary callback-state replay.

Sixteen fresh-process regressions pass for both endian orders and input
precisions, covering exact sums, late-infinity decline, wrong-layout failure
and real inexact sums, with explicit incoming-state checks. The selected core
cohort retains 750 passes and one legacy read-only guard after-state failure at
captured byte22 (x87 instruction-pointer metadata). The 124 Rust tests and strict Clippy
pass. The strict failure and prior failures remain unwaived; full-state and
release acceptance remain unresolved.

The [development205 report](benchmarks/development205/REPORT.md) separates the
production repair from private allocation-hint experiments. Six controls retain
252 outputs at 100k/1m/10m rows; the three copy/native roles have different work
and lifetime boundaries. Twelve fresh-process option runs retain168 outputs on
four complete 10m fixtures, without ratios, paired statistics, an Astropy timed
role or workflow qualification. Neither allocation hints nor the proposed
borrowed-input design are current production behavior. Existing development204
Kepler whole-output gates remain tied to their historical binaries; no fresh
whole-recipe claim is transferred to this revision. The denominator stays 0/10.

## Isolated borrowed-input study in development206

The [separate borrowed-input study](benchmarks/development206/REPORT.md) retains
strong owners and cooperative read leases, holds the GIL throughout reads, and
avoids N-sized native data/mask snapshots. It preserves the first-plus-pairwise-
tail tree, complete integer preflight and the previous domain fence. This code
is not integrated into Main or selected by the current public default.

Finite validation passed 121 Python checks, four generated mixed-exponent oracle
tests, 16 fresh-process state tests and 140 Rust tests in a separate linked test
harness. Two complete observed read/bin recipes passed their selected output
gates. Twelve private-helper timing matrices retain 504 outputs and 3,306 typed
references; two full observed bin-operator matrices retain 84 outputs and 13,034
references. The helper component calls internal `reduceat`, rather than a full
TimeSeries workflow. FITS reading is outside the bin-operator timing clock.
All fourteen reference stability screens failed, with clean and small helper
regressions. None supplies a qualified speed or project vote.

Four separate instrumented diagnostics retain 224 calls and 1,196 typed
references. They distinguish lifecycle phases from a distinct private native
preparation endpoint; their extra instrumentation and unequal endpoints do not
supply speed ratios or removable-time estimates. The findings motivate a new
loop specialization, without promoting the scalar borrowed prototype.

Valid initialized extents, no native/out-of-band writers and no incompatible
live Rust references must hold for the entire borrowed interval. The GIL and
lease registry do not establish universal alias safety, especially with opaque
terminal exporters. Private NumPy-owned output allocation differs from the
owned binding. Post-arithmetic cleanup and complete hidden-state parity remain
unproven. Current Main's strict x87 metadata failure remains retained.

## Isolated specialization in development207

The [new isolated module](benchmarks/development207/REPORT.md) specializes
precision, endian order, mask presence and missing-value handling outside the
inner loops. Its full integer preflight, first-plus-pairwise-tail tree, held
leases/GIL, output ownership and resource fence are retained. Current Main's
owned implementation and default are unchanged.

The new actual binary passed153 direct Python cases, four generated NumPy
oracle tests,16 fresh-process cases,136 Rust tests and strict Clippy. It does
not repeat or inherit as a fresh execution the earlier seven embedded lease
tests. Both complete observed read/bin recipes passed924 typed references.
Twelve helper matrices and two observed bin-operator matrices checked588 outputs
and16,340 typed references. All14 reference stability screens failed; clean and
small helper cases regressed, so no speed, promotion or project vote follows.

The numeric-domain notes distinguish checked exact rational inequalities from
conditional lattice/tree and source arguments. A separate NumPy source audit
finds complete endian normalization before one complete group-tail reduction,
without an8192-element arithmetic buffer boundary. Actual compiled dispatch,
ordinary IEEE controls, valid stable storage, unknown exporter aliases and
complete cleanup/state/failure behavior remain separate obligations. The
initial failed cached build is retained alongside a separately successful fresh-
target intervention; no unique cache mechanism or reducer source bug is proven.

## Prepared fixed benchmark

The separate frozen `benchmarks.default_mean` source lists 12 generated operator
cases: 100k/1m/10m rows, each with native-f64 clean/plain, big-endian-f64 NaN/plain,
native-f32 masked, and big-endian-f32 masked variants. Groups have 100 rows. This
is a declared subset of factors, not their full Cartesian product and not
observed astronomer workflows. No gap/index acceptance is inferred for a pure
helper component.

The reusable invocation is:

```sh
uv run --locked --no-sync python -B -m benchmarks.default_mean --list
uv run --locked --no-sync python -B -m benchmarks.default_mean \
  --case medium100k_f64_native_clean --output /fresh/output --cpu 1
```

Each complete case must retain42 outputs and 84 input-before/after manifests,
36 timed samples from12 balanced A1/A2/R rounds, one warmup per role and 2000
exact-rational paired bootstrap draws. R includes constructor/entry/exit and
owned packing. The entire A/A 95% CI must fit [.95,1.05];100× additionally requires
the speed lower bound>=100. CPU clocks and runtime telemetry are diagnostics,
never corrections or filters. No retry, trimming or outlier selection is
allowed. Local publicationfalse/projectvotes0 remains unconditional.

The policy is CPU 1/thread 1,384 MiB sampled owned-process RSS plus512 MiB reserve,
1200 s outer/1100 s new-call deadlines and512 MiB artifacts per case. The 12-case
maximum aggregate budget is 6 GiB and must be declared or split into complete
case packets. A reference refusal remains a refusal; no candidate-only result
or reduced dataset substitutes for it. Executed outcomes and refusals are retained in the
[203 report](benchmarks/development203/REPORT.md).

The [closed202 report](benchmarks/development202/REPORT.md) remains the historical
gap/index-only evidence, with both original-original screens failed. Its
source/native/archive identities and all failures remain immutable. Public
usage citations establish a concrete API route, not population frequency:
[Lightkurve bin API](https://lightkurve.github.io/lightkurve/reference/api/lightkurve.LightCurve.bin.html).
