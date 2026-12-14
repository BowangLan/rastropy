# Development204: measured kernel costs and typed-buffer optimization

The overall target remains unmet:0/10 engineering projects qualify, and no new
100×, population-coverage or full-state claim follows from this work. The
[closed203 evidence](../development203/REPORT.md) remains unchanged, including
its strict state failure and all14 failed timing-stability screens.

Four new diagnostics use the actual203 native binary, SHA256
`21f4f06fad1607686e6bfa7c6edb21e138f39488c2111e43e4b26107b35182d8`.
They split an unpatched public candidate call into constructor, entry, reduction
and exit clocks. All42 scheduled A1/A2/R outputs per case are retained and match
the genuine reference; every candidate records exactly one native acceptance
with its declared row/group counts. Six direct private preparations per case
also match genuine NumPy sums/counts byte-for-byte. Source/runtime/input pins,
all raw clocks and process cleanup records are retained.

These are diagnostic CPU-time medians. Split-clock instrumentation changes the
measurement boundary and cannot qualify an A/R speedup. The direct private
preparation excludes public finishing and scope work; its time is not directly
an equivalent substitute for the reference operator.

| Fixed input | Constructor ms | Entry ms | Public reduction ms | Exit ms | Reference reduction ms | Direct native preparation ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
|100k native f64, clean|1.061|1.436|1.289|0.042|0.360|0.715|
|100k big-endian f64, NaNs|1.047|1.330|1.351|0.045|0.663|0.583|
|10m native f64, clean|1.091|1.381|145.228|0.091|15.947|157.409|
|10m big-endian f64, NaNs|1.128|1.412|152.439|0.084|276.864|140.091|

All four processes exited successfully under the fixed384 MiB/300-second policy.
The168 public outputs and24 direct preparation oracles are finite empirical
checks, not a proof across the complete supported domain. The complete opaque
floating-environment parity gap remains unresolved.

The large-input costs justify prioritizing the kernel. The current native path
always copies, classifies and counts every value, while the reference clean path
avoids a value copy and derives counts from segment boundaries. The typed
revision below owns aligned integer-word buffers, normalizes byte order once
and counts locally per segment. It still must classify every
word, including hidden masked values, before floating arithmetic and preserve
the exact copied-first/pairwise-tail NumPy tree. No additional N-value buffer or
change to the128 MiB requested-buffer limit is allowed.

The smaller fused numeric-policy proposal remains unintegrated. The proposed
monitoring shortcut was rejected: freeing a CPython monitoring tool leaves its
events and callbacks, so unallocated tool IDs cannot justify skipping checks.
The executed typed-buffer revision is described below. The fused policy and
monitoring proposals supply no runtime result.

## Executed typed-buffer revision

The typed-word core was integrated without Python or private-API changes. Its
new release binary is SHA256
`29453d3c41175be0cfe8848eb6483e2acb75bedf5714c0ce766684083c46e48d`.
The uv locked/offline release build passed.262 focused Python checks,121 Rust
tests and strict release Clippy passed. The added84 Python cases include real
inexact early-segment controls and late invalid raw words/masks; all full
captured-state comparisons passed in that finite cohort.

The broader affected cohort remains failed:734 passed, one failed. That failure
occurred while establishing the test's required nonzero incoming x87 instruction
metadata, before the selected guard comparison. It is preserved as a failed
state witness; it does not establish a new candidate after-state counterexample.
The earlier203 after-state discrepancies remain unresolved and are not erased.

Four fresh phase diagnostics again retained168 matching public outputs and24
matching direct preparation oracles. On10-million-row inputs, the private CPU
medians were123.286 ms (clean native f64) and125.482 ms (big-endian f64 with NaNs).
The earlier diagnostics were157.409 and140.091 ms. These separate instrumented
runs suggest a modest change, not a qualified causal speedup.

External hardware sampling of64 actual native calls per large case found the
integer segment-mapping loop at28–30% of sampled cycles and the pairwise routine
at11–12% of the complete process, which also includes imports, input generation,
reference preparation and output checks. Unwinding/unknown samples limit precise
attribution. It did not use Python tracing, profiling callbacks or replacement
functions. Every sampled preparation matched genuine NumPy sums/counts. Sampling
perturbs execution and cannot qualify speed.

The closed old/new native-only comparison below isolates its private operation
boundary. The subsequent SIMD revision has its own source and measurements. The public10-project denominator remains
unchanged at0/10 and the100×/90% goal remains unmet.

Two complete observed Kepler `.read`/`.bin` recipes also passed against the typed
binary. Both A1/A2/R role sets closed without retries or resource violations;
the independent stdlib readers checked924 typed array references across all
25 input/27 output columns. Genuine quality filtering retained14242 of14280
original rows. These output gates reuse the frozen203 protocol with fresh204
admissions, source/native identities and terminal receipts. They establish no
full-state, speed or whole-project qualification.

Independent source review found no concrete blocker in typed snapshot ownership,
float-view lifetime, endian/count logic, requested-buffer accounting or the
unchanged reduction tree. The source argument depends on valid initialized
allocations, stable data, target layout and the declared compiler/IEEE premises;
it does not close the documented state/compiler/allocator/async gaps.

## Executed integer-SIMD revision

After the typed comparison closed, three reviewed Rust paths added integer
AVX2 mapping with runtime feature detection and the existing scalar fallback.
Typed snapshots, canonical-mask/partition preflight, the128MiB requested-buffer
limit, private ABI and complete-before-summation boundary are unchanged. The
floating addition tree and Python finishing are unchanged.

The new uv release build succeeded under768MiB; native SHA256 is
`88bc6b44c9f444bcdc8a33e30f704fb9ce099abb333c0ef92940b974343187a0`.
The focused Python cohort passed262, release Rust passed124 including direct
scalar/AVX2 lane/tail comparisons, strict Clippy passed, and the broader affected
cohort passed735. Actual NumPy CPU/OS feature detection reported AVX2 available;
the direct Rust tests independently check it before entering their comparisons.
A passing conditional test on an unsupported CPU would not validate SIMD.

The isolated optional-profile run **failed:384 passed, one failed**. The strict
read-only pipeline-guard test observed an after-state mismatch whose first
reported difference is byte22, in x87 instruction metadata. The new observation
is retained in `profile-SIMD.xml` and its complete failed controller phase. No
retry, assertion weakening, state-field masking or full-state waiver follows.
The earlier203 after-state failures and typed204 incoming-seed failure remain.
The new core pass does not erase this optional-profile after-state failure.

Fresh complete observed output gates and private typed-versus-SIMD timing are
therefore diagnostic-only. Neither can establish full-state, Astropy speed,
whole-workflow, release or population qualification; the ten-project denominator
remains0/10.

## Closed private comparisons

Both fixed matrices completed all12 generated cases at100k/1m/10m rows. Each
retained504 outputs,1008 input-before/after manifests,432 timed samples and12
separate genuine NumPy preparation references. Independent stdlib readback
checked3582 typed array references per matrix, every saved NPY body, raw clock
subtractions, the complete fixed42-call schedule and exact bootstrap statistics.
Combined totals are1008 outputs,2016 input manifests and864 timed samples.
These are finite empirical output checks, not a supported-domain or state proof.

A1/A2 select the OLD native library and R selects NEW in the same fresh process.
Both actual DLL identities, builtins and file hashes were checked; the smallest
fixed case completed before the remaining eleven were launched. Neither timed
role is Astropy. The genuine NumPy oracle is outside clocks. All generation,
loading, snapshots and hashing are outside the selected single-call clock.
The12 balanced rounds use seed20261209 and2000 exact-rational paired bootstrap
resamples, with no sample deletion or outlier correction. CPU/runtime telemetry
is diagnostic and never corrects times. All24 original/original stability screens
failed their predeclared entire95% interval inside[.95,1.05] requirement. No ratio
below qualifies speed or a project vote; ratios from the two studies must not be
multiplied into a causal combined gain.

| Fixed generated case | OLD21 / typed2945 | typed2945 / SIMD88bc |
| --- | ---: | ---: |
|medium100k_f64_native_clean|1.660×|1.347×|
|medium100k_f64_bigendian_nan|1.607×|1.454×|
|medium100k_f32_native_masked|1.310×|1.548×|
|medium100k_f32_bigendian_masked|1.452×|1.611×|
|large1m_f64_native_clean|1.489×|1.100×|
|large1m_f64_bigendian_nan|1.650×|1.248×|
|large1m_f32_native_masked|1.274×|1.605×|
|large1m_f32_bigendian_masked|1.597×|1.374×|
|super10m_f64_native_clean|1.288×|1.173×|
|super10m_f64_bigendian_nan|1.208×|1.005×|
|super10m_f32_native_masked|1.238×|1.168×|
|super10m_f32_bigendian_masked|1.248×|1.221×|

All cases closed without resource refusal or retry. The maximum sampled owned
RSS was324423680 bytes for the first matrix and349245440 bytes for the second,
below384MiB. Each case has a1200-second outer/1100-second new-call deadline,
CPU1/all numeric threads1,512MiB artifact and480MiB blob caps; each complete
12-case matrix declares a6GiB maximum aggregate artifact budget. These are
sampled process limits and logical artifact caps, not allocator upper-bound
proofs. The private summaries retain all failed stability screens and zero
qualification flags: [typed](native-comparison-summary.json),
[SIMD](native-comparison-SIMD-summary.json).

## Actual SIMD execution and remaining costs

All four new external hardware-sampling processes closed under384MiB/300seconds,
with64 genuine native calls per selected10m-row variant. Every sampled call
asserted exact sums/counts/global missingness against NumPy. The saved profiles
contain the expected actual AVX2 leaf for native/foreign f64 without a mask and
native/foreign f32 with a mask. This is execution evidence for those four
production branches; the direct scalar/SIMD Rust corpus covers all eight source
specializations. There is no new non-AVX2/non-x86 execution claim.

AVX2 mapping accounts for13.67–20.94% of sampled cycles in these complete
instrumented processes, which also include imports, input generation, reference
preparation and output checks. Those percentages are not kernel-only costs;
unknown/unwound samples and instrumentation limit attribution. These runs use
external perf sampling, with no Python tracing/profile callbacks or replacement
functions. They cannot qualify speed. [Sampling summary](SIMD-sampling-summary.json).

The [static review](machine-executed-review/EXECUTED_REVIEW.md) checks all eight
actual emitted mapping functions, inclusive-bound/shuffle constants, exact8-/4-byte
mask loads, runtime CPU/OS dispatch and the whole-column failure edge before
summation. It found no stronger ISA requirement or floating arithmetic in that
phase. Intel's VTEST bit-test exception contract is linked and archived there.
This is evidence about this binary, not all compilers, all memory addresses or
runtime floating-state neutrality.

A posthoc analysis of all retained timing records also finds median19533 minor
faults in selected10m-row f64 candidate observation windows and9766 for f32;
major-fault medians are zero. These counters span wider windows than the actual
workload clocks, at100Hz scheduler tick resolution. They identify memory/page
fault costs as a next investigation, without proving allocator causality,
subtracting overhead or selecting samples. All raw deltas are retained in the
[counter diagnostic](memory-counter-diagnostics.json).

## Evidence scope

All62 bounded execution phases are closed. Every phase retained cleanup,
per-phase original-input continuity and its resource-policy result; two nonzero
phases are the typed core seed failure and SIMD optional-profile after-state
failure, with no resource violations. See the
[closed phase index](closed-phase-index.json). Historical mutable Main input
paths were checked at each phase's closure, not falsely rechecked against later
Main. The old/typed/SIMD binaries and changed source bodies were preserved before
replacement. The repository contains unchanged source-packet copies and compact
summaries. Exact Root launchers are retained under `tools/` as text.

Full raw outputs, runtime manifests and controller records remain locally under
`benchmark-results/development204` and `/tmp/rastropy-Main-headroom188`. This
folder is not a relocated standalone full-evidence bundle. The closed203 bundle
remains separately available and unchanged. No wheel/full-suite/release,
full-state, Astropy speed, whole-workflow or population qualification follows.
The fixed denominator remains0/10; the100×/90% goal remains unmet.

Verify the published source and compact-summary bytes with:

```sh
uv run --offline --locked --no-sync python -B -S docs/benchmarks/development204/verify.py
```

That stdlib-only check verifies this folder's integrity. It does not re-execute
science or independently qualify the omitted raw runtime evidence.
